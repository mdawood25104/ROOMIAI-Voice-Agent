"""
Service Tools - Pre-Reservation Add-on Services

Exposes the catalog of pre-reservation add-ons (Breakfast, Laundry, Pet-Friendly)
to the voice agent so it can offer them after the room type is selected.
The actual attachment to a booking is handled by booking_tools.create_room_booking
via its `services` parameter.
"""

import traceback
from sqlalchemy import select

from backend.database.schemas import Service
from backend.database.connection import get_session_factory, ensure_tables_created

_db_initialized = False


async def _ensure_db_ready():
    global _db_initialized
    if not _db_initialized:
        await ensure_tables_created()
        _db_initialized = True


async def _seed_services_if_empty(session):
    """Seed default services if the services table is empty."""
    result = await session.execute(select(Service))
    if result.scalars().first():
        return

    print("[INFO] Seeding default services...")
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


def _billing_phrase(billing_type: str, price: float) -> str:
    """Human-friendly description of how a service is billed (for the voice agent)."""
    if billing_type == "per_person_per_night":
        return f"${price:.0f} per guest, per night"
    if billing_type == "per_night":
        return f"${price:.0f} per night"
    if billing_type == "per_booking":
        return f"${price:.0f} one-time"
    return f"${price:.0f}"


async def get_all_services() -> dict:
    """
    Return the active services catalog.

    Used by the voice agent to read out available add-ons after the guest
    chooses a room type. Each entry includes a `voice_phrase` the agent can
    speak directly.
    """
    try:
        await _ensure_db_ready()
        factory = get_session_factory()
        async with factory() as session:
            await _seed_services_if_empty(session)

            result = await session.execute(
                select(Service).where(Service.active == True)  # noqa: E712
            )
            services = result.scalars().all()

            catalog = []
            for s in services:
                price = float(s.price)
                catalog.append({
                    "name": s.name,
                    "code": s.code,
                    "description": s.description,
                    "price": price,
                    "billing_type": s.billing_type,
                    "voice_phrase": f"{s.name} at {_billing_phrase(s.billing_type, price)}",
                })

            if not catalog:
                return {
                    "services": [],
                    "message": "No add-on services are currently available."
                }

            spoken = "; ".join(c["voice_phrase"] for c in catalog)
            return {
                "services": catalog,
                "message": f"Our available add-on services are: {spoken}.",
            }

    except Exception as e:
        print(f"[ERROR] get_all_services FAILED: {e}")
        traceback.print_exc()
        return _fallback_services()


def _fallback_services() -> dict:
    """Static fallback when DB is unreachable — keeps the voice flow alive."""
    catalog = [
        {"name": "Breakfast", "code": "BREAKFAST",
         "description": "Daily breakfast buffet — billed per guest, per night.",
         "price": 15.0, "billing_type": "per_person_per_night",
         "voice_phrase": "Breakfast at $15 per guest, per night"},
        {"name": "Laundry Package", "code": "LAUNDRY",
         "description": "Daily laundry pickup and delivery — billed per night.",
         "price": 20.0, "billing_type": "per_night",
         "voice_phrase": "Laundry Package at $20 per night"},
        {"name": "Pet-Friendly Add-on", "code": "PET",
         "description": "Pets welcome with bed and bowls — billed per night.",
         "price": 30.0, "billing_type": "per_night",
         "voice_phrase": "Pet-Friendly Add-on at $30 per night"},
    ]
    return {
        "services": catalog,
        "message": "Our available add-on services are: "
                   "Breakfast at $15 per guest per night; "
                   "Laundry Package at $20 per night; "
                   "Pet-Friendly Add-on at $30 per night.",
    }
