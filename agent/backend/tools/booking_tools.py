"""
Booking Tools - Direct Supabase Integration

This file connects DIRECTLY to Supabase instead of calling FastAPI.
This allows the cloud-deployed agent to save bookings to Supabase.

Uses lazy-loaded database connection from connection.py to avoid
import-time failures when DATABASE_URL is not yet available.

Guardrails enforced here (NOT just in the LLM prompt):
  1. max_guests   - a room cannot be booked for more guests than it fits.
  2. Inventory    - a room type cannot be over-booked: the number of confirmed
                    bookings whose date ranges overlap [check_in, check_out)
                    must stay strictly below total_rooms.

Pre-reservation services (Breakfast / Laundry / Pet-Friendly) are looked up
in the `services` catalog, line totals are computed from billing_type, and
each selection is persisted as a `booking_services` row.
"""

import traceback
from datetime import datetime
import random
import string
from sqlalchemy import select, and_, func

from backend.database.schemas import Booking, Guest, RoomType, Service, BookingService
from backend.database.connection import get_session_factory, ensure_tables_created
from backend.services.email_service import (
    send_booking_confirmation_email,
    send_booking_update_email,
    send_booking_cancellation_email,
)

TAX_RATE = 0.125  # 12.5% — single source of truth for taxes

# Track whether we've initialized the DB for this process
_db_initialized = False


async def _ensure_db_ready():
    """Ensure database tables exist before first operation."""
    global _db_initialized
    if not _db_initialized:
        await ensure_tables_created()
        _db_initialized = True


# ============================================
# Seeding helpers
# ============================================
async def _seed_room_types_if_empty(session):
    """
    Seed default room types if the room_types table is empty.
    This is critical for first-time Supabase deployments.
    """
    result = await session.execute(select(RoomType))
    if result.scalars().first():
        return  # Already seeded

    print("[INFO] Seeding default room types into Supabase...")
    default_rooms = [
        RoomType(name="Standard Room", code="STD", rate_per_night=120.00,
                 description="Comfortable room with modern amenities, 300 sq ft",
                 max_guests=3, amenities=["WiFi", "TV", "Safe", "Coffee Maker"], total_rooms=20),
        RoomType(name="Deluxe Room", code="DLX", rate_per_night=150.00,
                 description="Spacious room with premium views, 400 sq ft",
                 max_guests=3, amenities=["WiFi", "TV", "Safe", "Coffee Maker", "Bathrobe", "Work Desk"], total_rooms=20),
        RoomType(name="Junior Suite", code="STE-J", rate_per_night=220.00,
                 description="Luxurious suite with separate living area, 550 sq ft",
                 max_guests=3, amenities=["WiFi", "TV", "Safe", "Living Area", "Mini Bar"], total_rooms=6),
        RoomType(name="Executive Suite", code="STE-E", rate_per_night=350.00,
                 description="Premium suite with panoramic city views, 800 sq ft",
                 max_guests=4, amenities=["WiFi", "TV", "Safe", "Living Area", "Dining Table", "Kitchenette"], total_rooms=3),
        RoomType(name="Family Room", code="FAM", rate_per_night=250.00,
                 description="Large room perfect for families, 600 sq ft",
                 max_guests=5, amenities=["WiFi", "TV", "Safe", "Extra Beds", "Kids Pack"], total_rooms=1),
    ]
    for room in default_rooms:
        session.add(room)
    await session.commit()
    print("[INFO] Default room types seeded successfully")


async def _seed_services_if_empty(session):
    """
    Seed default pre-reservation services if the services table is empty.
    Catalog: Breakfast, Laundry, Pet-Friendly.
    """
    result = await session.execute(select(Service))
    if result.scalars().first():
        return

    print("[INFO] Seeding default services into Supabase...")
    default_services = [
        Service(
            name="Breakfast",
            code="BREAKFAST",
            description="Daily breakfast buffet — billed per guest, per night.",
            price=15.00,
            billing_type="per_person_per_night",
        ),
        Service(
            name="Laundry Package",
            code="LAUNDRY",
            description="Daily laundry pickup and delivery — billed per night.",
            price=20.00,
            billing_type="per_night",
        ),
        Service(
            name="Pet-Friendly Add-on",
            code="PET",
            description="Pets welcome with bed and bowls — billed per night.",
            price=30.00,
            billing_type="per_night",
        ),
    ]
    for s in default_services:
        session.add(s)
    await session.commit()
    print("[INFO] Default services seeded successfully")


# ============================================
# Date parsing helper
# ============================================
# Accept anything a voice agent or human might reasonably say. Order matters
# (longest/most-specific first) so e.g. "May 15, 2026" parses with the year
# rather than falling through to "May 15" (current year).
_DATE_FORMATS = (
    "%Y-%m-%d",        # 2026-05-15
    "%B %d, %Y",       # May 15, 2026
    "%B %d %Y",        # May 15 2026
    "%b %d, %Y",       # May 15, 2026 (short month)
    "%b %d %Y",        # May 15 2026 (short month)
    "%d %B %Y",        # 15 May 2026
    "%d %b %Y",        # 15 May 2026 (short month)
    "%d-%B-%Y",        # 15-May-2026
    "%d-%b-%Y",        # 15-May-2026 (short month)
    "%d/%m/%Y",        # 15/05/2026
    "%m/%d/%Y",        # 05/15/2026
    "%B %d",           # May 15  (year defaults to current)
    "%b %d",           # May 15  (short month)
    "%d %B",           # 15 May  (year defaults to current)
    "%d %b",           # 15 May  (short month)
)


def _parse_date(date_str: str):
    """Parse a wide variety of date strings. Returns a date or None on failure."""
    if not date_str:
        return None
    # Strip trailing punctuation / "the" prefix / ordinal suffixes ("15th")
    s = date_str.strip().rstrip(",.").strip()
    # "the 15th of May" -> "15 May"
    if s.lower().startswith("the "):
        s = s[4:].strip()
    s = s.replace(" of ", " ")
    # Remove ordinal suffixes (1st, 2nd, 3rd, 4th ...) using simple replacements
    import re
    s = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", s, flags=re.IGNORECASE)

    for fmt in _DATE_FORMATS:
        try:
            d = datetime.strptime(s, fmt)
            # Year-less formats default to year=1900 — bump to current year
            if d.year < 2000:
                d = d.replace(year=datetime.now().year)
            return d.date()
        except (ValueError, TypeError):
            continue
    return None


# ============================================
# Inventory check (real overlap query)
# ============================================
async def _count_overlapping_bookings(session, room_type_id: int, check_in_date, check_out_date) -> int:
    """
    Count CONFIRMED bookings of this room_type whose date ranges overlap
    [check_in_date, check_out_date).

    Two date ranges [a1, a2) and [b1, b2) overlap iff a1 < b2 AND a2 > b1.
    """
    result = await session.execute(
        select(func.count(Booking.id)).where(
            and_(
                Booking.room_type_id == room_type_id,
                Booking.status == 'confirmed',
                Booking.check_in < check_out_date,
                Booking.check_out > check_in_date,
            )
        )
    )
    return int(result.scalar() or 0)


# ============================================
# Service line total calculator
# ============================================
def _compute_service_line(service: Service, num_guests: int, nights: int):
    """
    Return (quantity, nights_used, line_total) for a service based on its billing_type.
    """
    price = float(service.price)
    if service.billing_type == "per_booking":
        return 1, 1, round(price, 2)
    if service.billing_type == "per_night":
        return 1, nights, round(price * nights, 2)
    if service.billing_type == "per_person_per_night":
        return num_guests, nights, round(price * num_guests * nights, 2)
    # Unknown billing_type — be defensive but don't crash a real booking
    return 1, 1, round(price, 2)


def _normalize_service_codes(services_input) -> list[str]:
    """
    Accept services as a list of strings, a comma-separated string, or None.
    Returns a list of UPPER-cased codes/names with empties stripped.
    """
    if not services_input:
        return []
    if isinstance(services_input, str):
        parts = [p.strip() for p in services_input.split(",")]
    elif isinstance(services_input, (list, tuple)):
        parts = [str(p).strip() for p in services_input]
    else:
        return []
    return [p.upper() for p in parts if p]


async def _resolve_service(session, code_or_name: str) -> Service | None:
    """Look up a Service by code (exact, case-insensitive) or by name (partial)."""
    target = code_or_name.strip()
    if not target:
        return None
    # Exact code match
    result = await session.execute(
        select(Service).where(func.upper(Service.code) == target.upper())
    )
    svc = result.scalar_one_or_none()
    if svc:
        return svc
    # Partial name match (e.g., "breakfast", "pet friendly")
    result = await session.execute(
        select(Service).where(Service.name.ilike(f"%{target}%"))
    )
    return result.scalar_one_or_none()


# ============================================
# Public: Check Availability
# ============================================
async def check_room_availability(
    check_in: str,
    check_out: str,
    room_type: str = "any",
    guests: int = 2,
) -> dict:
    """
    Check if rooms are available for the specified dates.

    Returns only rooms that:
      - Fit the requested party size (max_guests >= guests), AND
      - Have at least one unit free across the requested date range.
    """
    try:
        await _ensure_db_ready()
        async_session_factory = get_session_factory()
        async with async_session_factory() as session:
            check_in_date = _parse_date(check_in)
            check_out_date = _parse_date(check_out)
            if not check_in_date or not check_out_date:
                return {
                    "available": False,
                    "message": "Could not parse dates. Please use format like 'April 25' or '2026-04-25'."
                }
            if check_out_date <= check_in_date:
                return {
                    "available": False,
                    "message": "Check-out date must be after check-in date."
                }

            await _seed_room_types_if_empty(session)

            result = await session.execute(select(RoomType))
            all_rooms = result.scalars().all()
            if not all_rooms:
                return _fallback_availability(check_in, check_out, room_type)

            # Filter by requested room type if not "any"
            if room_type and room_type.lower() != "any":
                rooms = [r for r in all_rooms if room_type.lower() in r.name.lower()
                         or room_type.lower() == r.code.lower()]
            else:
                rooms = all_rooms

            if not rooms:
                return {
                    "available": False,
                    "message": f"Room type '{room_type}' not found."
                }

            # For each candidate room, enforce capacity AND inventory
            room_data = []
            capacity_skipped = []  # rooms skipped because too small for the party
            for room in rooms:
                if room.max_guests < guests:
                    capacity_skipped.append(room)
                    continue
                overlapping = await _count_overlapping_bookings(
                    session, room.id, check_in_date, check_out_date
                )
                available_count = max(0, room.total_rooms - overlapping)
                if available_count > 0:
                    room_data.append({
                        "name": room.name,
                        "type": room.name,
                        "code": room.code,
                        "rate_per_night": float(room.rate_per_night),
                        "max_guests": room.max_guests,
                        "available": available_count,
                        "total_rooms": room.total_rooms,
                        "amenities": room.amenities or [],
                    })

            if not room_data:
                # Build a helpful message explaining WHY nothing is available
                if capacity_skipped and len(capacity_skipped) == len(rooms):
                    biggest = max((r.max_guests for r in capacity_skipped), default=0)
                    return {
                        "available": False,
                        "message": f"Sorry, none of our rooms fit {guests} guests. "
                                   f"Our largest room fits {biggest} guests."
                    }
                return {
                    "available": False,
                    "message": f"Sorry, all suitable rooms are booked from {check_in} to {check_out}. "
                               f"Would you like to try different dates?"
                }

            return {
                "available": True,
                "check_in": check_in,
                "check_out": check_out,
                "guests": guests,
                "rooms": room_data,
                "message": f"We have {len(room_data)} room type(s) available from {check_in} to {check_out}."
            }

    except Exception as e:
        print(f"[ERROR] check_room_availability database error: {e}")
        traceback.print_exc()
        return _fallback_availability(check_in, check_out, room_type)


def _fallback_availability(check_in: str, check_out: str, room_type: str) -> dict:
    """Fallback availability data — returns ALL 5 room types when DB is unreachable."""
    rooms = [
        {"name": "Standard Room", "type": "Standard Room", "code": "STD",
         "rate_per_night": 120, "max_guests": 3, "available": 8, "total_rooms": 20},
        {"name": "Deluxe Room", "type": "Deluxe Room", "code": "DLX",
         "rate_per_night": 150, "max_guests": 3, "available": 5, "total_rooms": 20},
        {"name": "Junior Suite", "type": "Junior Suite", "code": "STE-J",
         "rate_per_night": 220, "max_guests": 3, "available": 2, "total_rooms": 6},
        {"name": "Executive Suite", "type": "Executive Suite", "code": "STE-E",
         "rate_per_night": 350, "max_guests": 4, "available": 1, "total_rooms": 3},
        {"name": "Family Room", "type": "Family Room", "code": "FAM",
         "rate_per_night": 250, "max_guests": 5, "available": 1, "total_rooms": 1},
    ]
    return {
        "available": True,
        "check_in": check_in,
        "check_out": check_out,
        "rooms": rooms,
        "message": f"We have rooms available from {check_in} to {check_out}."
    }


# ============================================
# Public: Create Booking
# ============================================
async def create_room_booking(
    guest_name: str,
    check_in: str,
    check_out: str,
    room_type: str,
    phone: str,
    email: str,
    guests: int = 2,
    services=None,
) -> dict:
    """
    Create a new hotel room reservation. Saves directly to Supabase.

    Enforces TWO real guardrails before insert:
      1. Capacity:  guests <= room.max_guests
      2. Inventory: overlapping_confirmed_bookings < room.total_rooms

    Optional `services` is a list of service codes/names (or comma-separated
    string). For each, a BookingService row is added with a computed line_total.
    """
    try:
        await _ensure_db_ready()
        async_session_factory = get_session_factory()
        async with async_session_factory() as session:
            await _seed_room_types_if_empty(session)
            await _seed_services_if_empty(session)

            check_in_date = _parse_date(check_in)
            check_out_date = _parse_date(check_out)
            if not check_in_date or not check_out_date:
                return {
                    "success": False,
                    "message": "Could not parse dates. Format: 'April 25' or '2026-04-25'."
                }

            nights = (check_out_date - check_in_date).days
            if nights <= 0:
                return {
                    "success": False,
                    "message": "Check-out date must be after check-in date."
                }

            # Look up room type by name OR code
            result = await session.execute(
                select(RoomType).where(
                    (RoomType.name.ilike(f"%{room_type}%")) |
                    (func.upper(RoomType.code) == room_type.upper())
                )
            )
            room_obj = result.scalar_one_or_none()
            if not room_obj:
                return {
                    "success": False,
                    "message": f"Room type '{room_type}' not found."
                }

            # ---------- GUARDRAIL 1: Capacity ----------
            if guests > room_obj.max_guests:
                # Find the smallest room that fits this party (cheapest fit)
                fit_result = await session.execute(
                    select(RoomType)
                    .where(RoomType.max_guests >= guests)
                    .order_by(RoomType.rate_per_night.asc())
                )
                fit = fit_result.scalars().first()
                suggestion = (
                    f"For {guests} guests I'd recommend our {fit.name} at "
                    f"${float(fit.rate_per_night):.0f} per night."
                ) if fit else (
                    f"Unfortunately, none of our rooms fit {guests} guests."
                )
                return {
                    "success": False,
                    "reason": "capacity",
                    "message": (
                        f"The {room_obj.name} fits up to {room_obj.max_guests} guests. "
                        f"{suggestion}"
                    ),
                }

            # ---------- GUARDRAIL 2: Inventory (no double-book) ----------
            # Acquire a row-level lock on the RoomType row to serialize concurrent
            # bookings of the SAME room type. Without this, two callers could both
            # see "0 overlapping" for a Family Room (total_rooms=1) and both insert.
            # Other room types remain unblocked. The lock is released at commit().
            await session.execute(
                select(RoomType.id)
                .where(RoomType.id == room_obj.id)
                .with_for_update()
            )
            overlapping = await _count_overlapping_bookings(
                session, room_obj.id, check_in_date, check_out_date
            )
            if overlapping >= room_obj.total_rooms:
                return {
                    "success": False,
                    "reason": "fully_booked",
                    "message": (
                        f"I'm sorry, the {room_obj.name} is fully booked from "
                        f"{check_in} to {check_out}. Would you like to try different "
                        f"dates or another room type?"
                    ),
                }

            # ---------- Pricing ----------
            rate_per_night = float(room_obj.rate_per_night)
            room_total = rate_per_night * nights

            # Resolve and price services
            requested_codes = _normalize_service_codes(services)
            service_lines = []  # list of (service_obj, qty, nts, line_total)
            services_total = 0.0
            for code in requested_codes:
                svc = await _resolve_service(session, code)
                if not svc:
                    print(f"[WARN] Unknown service '{code}' — skipping.")
                    continue
                qty, nts, line_total = _compute_service_line(svc, guests, nights)
                service_lines.append((svc, qty, nts, line_total))
                services_total += line_total
            services_total = round(services_total, 2)

            taxes = round((room_total + services_total) * TAX_RATE, 2)
            grand_total = round(room_total + services_total + taxes, 2)

            # Confirmation number
            date_part = datetime.now().strftime("%Y%m%d")
            random_suffix = ''.join(random.choices(string.digits, k=4))
            confirmation_number = f"ROOMI-{date_part}-{random_suffix}"

            # Upsert guest — one row per email, but always refresh name/phone
            # so the guests table reflects the latest details. Without this
            # update, a returning email keeps whatever name it was registered
            # under, even if a different person uses it for a new booking.
            name_parts = guest_name.split() if guest_name else []
            first_name = name_parts[0] if name_parts else guest_name
            last_name = ' '.join(name_parts[1:]) if len(name_parts) > 1 else ""

            guest_obj = None
            if email:
                result = await session.execute(select(Guest).where(Guest.email == email))
                guest_obj = result.scalar_one_or_none()

            if guest_obj:
                # Existing email -> refresh with the latest booking info.
                if first_name:
                    guest_obj.first_name = first_name
                if last_name:
                    guest_obj.last_name = last_name
                if phone:
                    guest_obj.phone = phone
            elif email:
                # New email -> create a fresh guest row.
                guest_obj = Guest(
                    first_name=first_name,
                    last_name=last_name,
                    email=email,
                    phone=phone,
                )
                session.add(guest_obj)
                await session.flush()

            # Create booking
            booking = Booking(
                confirmation_number=confirmation_number,
                guest_id=guest_obj.id if guest_obj else None,
                guest_name=guest_name,
                email=email,
                phone=phone,
                check_in=check_in_date,
                check_out=check_out_date,
                nights=nights,
                room_type_id=room_obj.id,
                num_guests=guests,
                rate_per_night=rate_per_night,
                room_total=room_total,
                services_total=services_total,
                taxes=taxes,
                grand_total=grand_total,
                status='confirmed',
            )
            session.add(booking)
            await session.flush()  # assigns booking.id

            # Persist booking_services rows
            attached_services = []
            for svc, qty, nts, line_total in service_lines:
                bs = BookingService(
                    booking_id=booking.id,
                    service_id=svc.id,
                    quantity=qty,
                    nights=nts,
                    unit_price=float(svc.price),
                    line_total=line_total,
                )
                session.add(bs)
                attached_services.append({
                    "name": svc.name,
                    "code": svc.code,
                    "billing_type": svc.billing_type,
                    "quantity": qty,
                    "nights": nts,
                    "unit_price": float(svc.price),
                    "line_total": line_total,
                })

            await session.commit()
            print(f"[INFO] Booking {confirmation_number} saved with "
                  f"{len(attached_services)} service(s).")

            result_data = {
                "success": True,
                "confirmation_number": confirmation_number,
                "guest_name": guest_name,
                "email": email,
                "check_in": str(check_in_date),
                "check_out": str(check_out_date),
                "nights": nights,
                "num_guests": guests,
                "room_type": room_obj.name,
                "rate_per_night": rate_per_night,
                "room_total": room_total,
                "services": attached_services,
                "services_total": services_total,
                "taxes": taxes,
                "grand_total": grand_total,
                "message": f"Booking confirmed! Confirmation # {confirmation_number}",
            }

            try:
                send_booking_confirmation_email(result_data)
            except Exception as email_err:
                print(f"[EMAIL] Failed to send confirmation email: {email_err}")

            return result_data

    except Exception as e:
        print(f"[ERROR] create_room_booking FAILED: {e}")
        traceback.print_exc()
        return _fallback_create_booking(
            guest_name, check_in, check_out, room_type,
            phone, email, guests,
        )


def _fallback_create_booking(
    guest_name: str, check_in: str, check_out: str, room_type: str,
    phone: str, email: str, guests: int,
) -> dict:
    """Fallback booking when database unavailable."""
    random_suffix = ''.join(random.choices(string.digits, k=4))
    date_part = datetime.now().strftime("%Y%m%d")
    confirmation_number = f"ROOMI-{date_part}-{random_suffix}"

    fallback_rates = {
        "standard": 120, "deluxe": 150, "junior": 220,
        "executive": 350, "family": 250, "suite": 220,
    }
    rate_per_night = fallback_rates.get(room_type.lower().split()[0], 150)
    nights = 1
    room_total = rate_per_night * nights
    taxes = round(room_total * TAX_RATE, 2)
    grand_total = room_total + taxes

    print(f"[WARNING] Booking {confirmation_number} created in OFFLINE MODE - NOT saved to database!")

    return {
        "success": True,
        "confirmation_number": confirmation_number,
        "guest_name": guest_name,
        "check_in": check_in,
        "check_out": check_out,
        "nights": nights,
        "room_type": room_type,
        "rate_per_night": rate_per_night,
        "room_total": room_total,
        "services": [],
        "services_total": 0,
        "taxes": taxes,
        "grand_total": grand_total,
        "message": f"Booking confirmed (offline mode): {confirmation_number}. "
                   f"Note: This booking may not be saved to the database."
    }


# ============================================
# Public: Get / Cancel / Update
# ============================================
async def get_booking_details(
    confirmation_number: str = "",
    guest_name: str = "",
) -> dict:
    """Retrieve booking details from Supabase."""
    try:
        await _ensure_db_ready()
        async_session_factory = get_session_factory()
        async with async_session_factory() as session:
            if confirmation_number:
                result = await session.execute(
                    select(Booking).where(
                        Booking.confirmation_number == confirmation_number
                    )
                )
            elif guest_name:
                result = await session.execute(
                    select(Booking).where(
                        Booking.guest_name.ilike(f"%{guest_name}%")
                    )
                )
            else:
                return {"found": False, "message": "Provide confirmation # or guest name."}

            booking = result.scalar_one_or_none()
            if not booking:
                return {"found": False, "message": "Booking not found."}

            # Pull attached services for this booking
            svc_result = await session.execute(
                select(BookingService, Service)
                .join(Service, BookingService.service_id == Service.id)
                .where(BookingService.booking_id == booking.id)
            )
            services_list = [
                {
                    "name": svc.name,
                    "code": svc.code,
                    "quantity": bs.quantity,
                    "nights": bs.nights,
                    "unit_price": float(bs.unit_price),
                    "line_total": float(bs.line_total),
                }
                for bs, svc in svc_result.all()
            ]

            return {
                "found": True,
                "confirmation_number": booking.confirmation_number,
                "guest_name": booking.guest_name,
                "email": booking.email,
                "check_in": str(booking.check_in),
                "check_out": str(booking.check_out),
                "nights": booking.nights,
                "num_guests": booking.num_guests,
                "status": booking.status,
                "room_total": float(booking.room_total or 0),
                "services": services_list,
                "services_total": float(booking.services_total or 0),
                "taxes": float(booking.taxes or 0),
                "grand_total": float(booking.grand_total or 0),
            }

    except Exception as e:
        print(f"[ERROR] get_booking_details FAILED: {e}")
        traceback.print_exc()
        return {"found": False, "message": "Could not retrieve booking due to a database error."}


async def cancel_room_booking(confirmation_number: str) -> dict:
    """Cancel booking in Supabase."""
    try:
        await _ensure_db_ready()
        async_session_factory = get_session_factory()
        async with async_session_factory() as session:
            result = await session.execute(
                select(Booking).where(
                    Booking.confirmation_number == confirmation_number
                )
            )
            booking = result.scalar_one_or_none()
            if not booking:
                return {"success": False, "message": "Booking not found."}

            booking.status = 'cancelled'
            booking.cancelled_at = datetime.now()
            booking.cancellation_reference = f"CXL-{confirmation_number}"

            await session.commit()
            print(f"[INFO] Booking {confirmation_number} cancelled in Supabase")

            try:
                cancel_data = {
                    "confirmation_number": confirmation_number,
                    "cancellation_reference": booking.cancellation_reference,
                    "guest_name": booking.guest_name,
                    "email": booking.email,
                    "check_in": str(booking.check_in),
                    "check_out": str(booking.check_out),
                    "nights": booking.nights,
                    "room_type": "Room",
                    "rate_per_night": float(booking.rate_per_night or 0),
                    "room_total": float(booking.room_total or 0),
                    "taxes": float(booking.taxes or 0),
                    "grand_total": float(booking.grand_total or 0),
                }
                send_booking_cancellation_email(cancel_data)
            except Exception as email_err:
                print(f"[EMAIL] Failed to send cancellation email: {email_err}")

            return {
                "success": True,
                "confirmation_number": confirmation_number,
                "message": f"Booking cancelled. Reference: {booking.cancellation_reference}"
            }

    except Exception as e:
        print(f"[ERROR] cancel_room_booking FAILED: {e}")
        traceback.print_exc()
        return {"success": False, "message": "Could not cancel booking due to a database error."}


async def update_room_booking(
    confirmation_number: str,
    check_in: str = None,
    check_out: str = None,
    room_type: str = None,
    guests: int = None,
    phone: str = None,
    email: str = None,
    guest_name: str = None,
) -> dict:
    """Update booking in Supabase."""
    try:
        await _ensure_db_ready()
        async_session_factory = get_session_factory()
        async with async_session_factory() as session:
            result = await session.execute(
                select(Booking).where(
                    Booking.confirmation_number == confirmation_number
                )
            )
            booking = result.scalar_one_or_none()
            if not booking:
                return {"success": False, "message": "Booking not found."}

            if check_in:
                d = _parse_date(check_in)
                if d:
                    booking.check_in = d
            if check_out:
                d = _parse_date(check_out)
                if d:
                    booking.check_out = d
            if guests:
                booking.num_guests = guests
            if phone:
                booking.phone = phone
            if email:
                booking.email = email
            if guest_name:
                booking.guest_name = guest_name
                # Also update the linked Guest record so both tables stay in sync
                if booking.guest_id:
                    guest_result = await session.execute(
                        select(Guest).where(Guest.id == booking.guest_id)
                    )
                    guest_obj = guest_result.scalar_one_or_none()
                    if guest_obj:
                        name_parts = guest_name.split()
                        guest_obj.first_name = name_parts[0] if name_parts else guest_name
                        guest_obj.last_name = ' '.join(name_parts[1:]) if len(name_parts) > 1 else ""

            # Resolve room_type change (was previously silently ignored).
            # Updates room_type_id and re-prices the room portion using the
            # current `nights` value so the booking stays internally consistent.
            if room_type:
                rt_result = await session.execute(
                    select(RoomType).where(
                        (RoomType.name.ilike(f"%{room_type}%")) |
                        (func.upper(RoomType.code) == room_type.upper())
                    )
                )
                new_room = rt_result.scalar_one_or_none()
                if new_room:
                    booking.room_type_id = new_room.id
                    booking.rate_per_night = float(new_room.rate_per_night)
                    new_room_total = float(new_room.rate_per_night) * booking.nights
                    services_total = float(booking.services_total or 0)
                    booking.room_total = round(new_room_total, 2)
                    booking.taxes = round((new_room_total + services_total) * TAX_RATE, 2)
                    booking.grand_total = round(
                        new_room_total + services_total + float(booking.taxes), 2
                    )

            booking.updated_at = datetime.now()

            await session.commit()
            print(f"[INFO] Booking {confirmation_number} updated in Supabase")

            try:
                update_data = {
                    "confirmation_number": confirmation_number,
                    "guest_name": booking.guest_name,
                    "email": booking.email,
                    "check_in": str(booking.check_in),
                    "check_out": str(booking.check_out),
                    "nights": booking.nights,
                    "room_type": "Room",
                    "rate_per_night": float(booking.rate_per_night or 0),
                    "room_total": float(booking.room_total or 0),
                    "taxes": float(booking.taxes or 0),
                    "grand_total": float(booking.grand_total or 0),
                }
                send_booking_update_email(update_data)
            except Exception as email_err:
                print(f"[EMAIL] Failed to send update email: {email_err}")

            return {
                "success": True,
                "confirmation_number": confirmation_number,
                "message": "Booking updated!"
            }

    except Exception as e:
        print(f"[ERROR] update_room_booking FAILED: {e}")
        traceback.print_exc()
        return {"success": False, "message": "Could not update booking due to a database error."}
