"""
Booking API Routes - FastAPI Endpoints for Reservation Operations

POST /bookings - Create a new reservation
GET /bookings/{confirmation_number} - Retrieve booking details
PATCH /bookings/{confirmation_number} - Update booking details
DELETE /bookings/{confirmation_number} - Cancel a booking
GET /bookings/ - List all bookings
GET /bookings/search/by-name - Search bookings by guest name
"""

from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, func
from datetime import datetime
import random
import string

from backend.database.connection import get_db_session
from backend.database.schemas import Booking, RoomType
from backend.models.booking import (
    BookingCreate,
    BookingResponse,
    BookingUpdateRequest,
    BookingUpdateResponse,
    CancelBookingRequest,
    CancelBookingResponse,
    BookingInDB
)
from backend.tools.booking_tools import create_room_booking
from backend.utils.date_parser import parse_date, calculate_nights

router = APIRouter(prefix="/bookings", tags=["Bookings"])

TAX_RATE = 0.125  # 12.5% tax — single source of truth


async def _resolve_room_type(db: AsyncSession, room_type_str: str) -> RoomType:
    """
    Look up a room type by name or code (case-insensitive).
    Returns the RoomType ORM object or raises HTTPException(404).
    """
    room_type_lower = room_type_str.strip().lower()

    # Try matching by code first (exact, case-insensitive)
    result = await db.execute(
        select(RoomType).where(func.lower(RoomType.code) == room_type_lower)
    )
    rt = result.scalars().first()
    if rt:
        return rt

    # Try matching by name (partial, case-insensitive)
    result = await db.execute(
        select(RoomType).where(func.lower(RoomType.name).contains(room_type_lower))
    )
    rt = result.scalars().first()
    if rt:
        return rt

    # Raise a helpful error
    all_types = await db.execute(select(RoomType.name, RoomType.code))
    available = [f"{r.name} ({r.code})" for r in all_types]
    raise HTTPException(
        status_code=422,
        detail=f"Unknown room type: '{room_type_str}'. Available: {', '.join(available)}"
    )


def _calculate_pricing(rate_per_night: float, nights: int) -> dict:
    """Calculate room_total, taxes, and grand_total from rate and nights."""
    room_total = round(rate_per_night * nights, 2)
    taxes = round(room_total * TAX_RATE, 2)
    grand_total = round(room_total + taxes, 2)
    return {
        "rate_per_night": float(rate_per_night),
        "room_total": room_total,
        "taxes": taxes,
        "grand_total": grand_total,
    }


@router.post("/", response_model=BookingResponse)
async def create_booking(booking: BookingCreate, db: AsyncSession = Depends(get_db_session)):
    """
    Create a new room reservation.

    Delegates to backend.tools.booking_tools.create_room_booking so that the
    REST API enforces the same capacity, inventory (no double-book), and
    services logic as the voice agent. Without this delegation, anyone
    POSTing to /api/v1/bookings/ would bypass all guardrails.
    """
    result = await create_room_booking(
        guest_name=booking.guest_name,
        check_in=booking.check_in,
        check_out=booking.check_out,
        room_type=booking.room_type,
        phone=booking.phone,
        email=booking.email,
        guests=booking.guests,
        services=booking.services,
    )

    if not result.get("success"):
        # Map domain errors (capacity, fully_booked, bad dates) to 422
        raise HTTPException(status_code=422, detail=result.get("message", "Booking failed"))

    return BookingResponse(
        success=True,
        confirmation_number=result["confirmation_number"],
        guest_name=result["guest_name"],
        check_in=result["check_in"],
        check_out=result["check_out"],
        nights=result["nights"],
        room_type=result["room_type"],
        rate_per_night=result["rate_per_night"],
        room_total=result["room_total"],
        services=result.get("services", []),
        services_total=result.get("services_total", 0.0),
        taxes=result["taxes"],
        grand_total=result["grand_total"],
        status="confirmed",
        message=result.get("message", f"Booking confirmed! {result['confirmation_number']}"),
    )


def _booking_to_dict(booking: Booking, room_type_name: str) -> dict:
    """Convert a Booking ORM object to a response-friendly dict."""
    return {
        "confirmation_number": booking.confirmation_number,
        "guest_name": booking.guest_name,
        "email": booking.email,
        "phone": booking.phone,
        "check_in": str(booking.check_in),
        "check_out": str(booking.check_out),
        "nights": booking.nights,
        "room_type": room_type_name,
        "room_type_id": booking.room_type_id,
        "num_guests": booking.num_guests,
        "rate_per_night": float(booking.rate_per_night) if booking.rate_per_night else None,
        "room_total": float(booking.room_total) if booking.room_total else None,
        "taxes": float(booking.taxes) if booking.taxes else None,
        "grand_total": float(booking.grand_total) if booking.grand_total else None,
        "status": booking.status,
        "cancellation_reference": booking.cancellation_reference,
        "cancellation_reason": booking.cancellation_reason,
        "cancelled_at": str(booking.cancelled_at) if booking.cancelled_at else None,
        "created_at": str(booking.created_at) if booking.created_at else None,
        "updated_at": str(booking.updated_at) if booking.updated_at else None,
    }


async def _get_room_type_name(db: AsyncSession, room_type_id: int) -> str:
    """Get room type name by ID."""
    result = await db.execute(select(RoomType.name).where(RoomType.id == room_type_id))
    name = result.scalar()
    return name or "Unknown"


@router.get("/{confirmation_number}")
async def get_booking(confirmation_number: str, db: AsyncSession = Depends(get_db_session)):
    """Retrieve booking details by confirmation number."""
    
    result = await db.execute(select(Booking).where(Booking.confirmation_number == confirmation_number))
    booking = result.scalars().first()
    
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    
    room_type_name = await _get_room_type_name(db, booking.room_type_id)
    
    return {
        "found": True,
        "booking": _booking_to_dict(booking, room_type_name)
    }


@router.get("/search/by-name")
async def search_booking_by_name(guest_name: str, db: AsyncSession = Depends(get_db_session)):
    """Search bookings by guest name."""
    
    result = await db.execute(select(Booking).where(Booking.guest_name.ilike(f"%{guest_name}%")).limit(10))
    bookings = result.scalars().all()
    
    bookings_list = []
    for booking in bookings:
        room_type_name = await _get_room_type_name(db, booking.room_type_id)
        bookings_list.append(_booking_to_dict(booking, room_type_name))
    
    return {
        "found": len(bookings_list) > 0,
        "count": len(bookings_list),
        "bookings": bookings_list
    }


@router.patch("/{confirmation_number}", response_model=BookingUpdateResponse)
async def update_booking(
    confirmation_number: str,
    update_data: BookingUpdateRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Update an existing booking with new details."""
    
    # Find the booking
    result = await db.execute(select(Booking).where(Booking.confirmation_number == confirmation_number))
    booking = result.scalars().first()
    
    if not booking:
        raise HTTPException(status_code=404, detail=f"Booking {confirmation_number} not found")
    
    # Don't allow updates on cancelled bookings
    if booking.status == "cancelled":
        raise HTTPException(
            status_code=409,
            detail=f"Cannot update cancelled booking. Contact hotel for assistance."
        )
    
    # Reject empty update payload
    update_dict = update_data.dict(exclude_unset=True)
    if not update_dict:
        raise HTTPException(status_code=422, detail="No fields provided for update")
    
    # Track changes for response
    changes_dict = {}
    old_total = float(booking.grand_total) if booking.grand_total else 0
    recalculate_pricing = False
    
    # Prepare update values
    update_values = {}
    
    try:
        # Handle date changes — parse strings to date objects
        if "check_in" in update_dict:
            new_check_in = parse_date(update_dict["check_in"])
            changes_dict["check_in"] = f"{booking.check_in} → {new_check_in}"
            update_values["check_in"] = new_check_in
            recalculate_pricing = True
        
        if "check_out" in update_dict:
            new_check_out = parse_date(update_dict["check_out"])
            changes_dict["check_out"] = f"{booking.check_out} → {new_check_out}"
            update_values["check_out"] = new_check_out
            recalculate_pricing = True
        
        # Handle room type change — resolve string to FK
        if "room_type" in update_dict:
            new_room_type_obj = await _resolve_room_type(db, update_dict["room_type"])
            old_room_name = await _get_room_type_name(db, booking.room_type_id)
            changes_dict["room_type"] = f"{old_room_name} → {new_room_type_obj.name}"
            update_values["room_type_id"] = new_room_type_obj.id
            recalculate_pricing = True
        
        # Handle guest count change
        if "guests" in update_dict and update_dict["guests"] != booking.num_guests:
            changes_dict["num_guests"] = f"{booking.num_guests} → {update_dict['guests']}"
            update_values["num_guests"] = update_dict["guests"]
        
        # Handle other field changes
        if "phone" in update_dict and update_dict["phone"] != booking.phone:
            changes_dict["phone"] = "***updated***"
            update_values["phone"] = update_dict["phone"]
        if "email" in update_dict and update_dict["email"] != booking.email:
            changes_dict["email"] = "***updated***"
            update_values["email"] = update_dict["email"]
        if "guest_name" in update_dict and update_dict["guest_name"] != booking.guest_name:
            changes_dict["guest_name"] = f"{booking.guest_name} → {update_dict['guest_name']}"
            update_values["guest_name"] = update_dict["guest_name"]

        # Recalculate pricing if dates or room type changed
        if recalculate_pricing:
            final_check_in = update_values.get("check_in", booking.check_in)
            final_check_out = update_values.get("check_out", booking.check_out)
            final_room_type_id = update_values.get("room_type_id", booking.room_type_id)
            
            nights = (final_check_out - final_check_in).days
            if nights <= 0:
                raise ValueError("Check-out must be after check-in")
            
            # Get rate from DB
            rt_result = await db.execute(select(RoomType.rate_per_night).where(RoomType.id == final_room_type_id))
            rate = float(rt_result.scalar())
            
            pricing = _calculate_pricing(rate, nights)
            update_values["nights"] = nights
            update_values["rate_per_night"] = pricing["rate_per_night"]
            update_values["room_total"] = pricing["room_total"]
            update_values["taxes"] = pricing["taxes"]
            update_values["grand_total"] = pricing["grand_total"]
            
            changes_dict["nights"] = f"{booking.nights} → {nights}"
            changes_dict["grand_total"] = f"{old_total} → {pricing['grand_total']}"
    
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    
    if not update_values:
        raise HTTPException(status_code=422, detail="No actual changes detected")
    
    # Add update timestamp
    update_values["updated_at"] = datetime.utcnow()
    
    # Execute update
    await db.execute(
        update(Booking)
        .where(Booking.confirmation_number == confirmation_number)
        .values(**update_values)
    )
    await db.commit()
    
    # Fetch updated booking
    result = await db.execute(select(Booking).where(Booking.confirmation_number == confirmation_number))
    updated_booking = result.scalars().first()
    room_type_name = await _get_room_type_name(db, updated_booking.room_type_id)
    
    # Send update email (fire-and-forget)
    async def _send_update():
        try:
            html_body = build_update_email({
                "confirmation_number": confirmation_number,
                "guest_name": updated_booking.guest_name,
                "changes": changes_dict,
                "old_total": old_total,
                "new_total": float(updated_booking.grand_total) if updated_booking.grand_total else None,
                "check_in": str(updated_booking.check_in),
                "check_out": str(updated_booking.check_out),
                "room_type": room_type_name,
            })
        except Exception as e:
            print(f"[WARN] Failed to prepare update email: {e}")
    
    # Email is saved in the database - not sending actual emails
    
    booking_dict = _booking_to_dict(updated_booking, room_type_name)
    
    return BookingUpdateResponse(
        success=True,
        confirmation_number=confirmation_number,
        message=f"Booking updated successfully. {len(changes_dict)} field(s) changed.",
        changes=changes_dict,
        old_total=old_total,
        new_total=float(updated_booking.grand_total) if updated_booking.grand_total else None,
        booking=BookingInDB(**booking_dict) if booking_dict else None
    )


@router.delete("/{confirmation_number}")
async def cancel_booking(confirmation_number: str, reason: str = "", db: AsyncSession = Depends(get_db_session)):
    """Cancel an existing booking (soft-delete via status change)."""
    
    result = await db.execute(select(Booking).where(Booking.confirmation_number == confirmation_number))
    booking = result.scalars().first()
    
    if not booking:
        raise HTTPException(status_code=404, detail=f"Booking {confirmation_number} not found")
    
    # If already cancelled, return idempotent success response
    if booking.status == "cancelled":
        return CancelBookingResponse(
            success=True,
            confirmation_number=confirmation_number,
            cancellation_reference=booking.cancellation_reference or f"CXL-{confirmation_number}",
            refund_eligible=True,
            message=f"Booking was already cancelled on {booking.cancelled_at.strftime('%Y-%m-%d') if booking.cancelled_at else 'an earlier date'}. Cancellation reference: {booking.cancellation_reference}"
        )
    
    # Update status to cancelled
    cancellation_ref = f"CXL-{confirmation_number}"
    now = datetime.utcnow()
    
    await db.execute(
        update(Booking)
        .where(Booking.confirmation_number == confirmation_number)
        .values(
            status="cancelled",
            cancellation_reference=cancellation_ref,
            cancellation_reason=reason if reason else "Customer requested cancellation",
            cancelled_at=now,
            updated_at=now
        )
    )
    await db.commit()

    # Email is saved in the database - not sending actual emails

    return CancelBookingResponse(
        success=True,
        confirmation_number=confirmation_number,
        cancellation_reference=cancellation_ref,
        refund_eligible=True,
        message=f"Booking cancelled successfully. Reference: {cancellation_ref}. Full refund in 5-7 business days."
    )


@router.get("/")
async def list_bookings(status: str = None, limit: int = 20, db: AsyncSession = Depends(get_db_session)):
    """List all bookings with optional status filter."""
    
    query = select(Booking)
    if status:
        query = query.where(Booking.status == status)
    
    query = query.order_by(Booking.created_at.desc()).limit(limit)
    result = await db.execute(query)
    bookings = result.scalars().all()
    
    bookings_list = []
    for booking in bookings:
        room_type_name = await _get_room_type_name(db, booking.room_type_id)
        bookings_list.append(_booking_to_dict(booking, room_type_name))
    
    return {
        "count": len(bookings_list),
        "bookings": bookings_list
    }
