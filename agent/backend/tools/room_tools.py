"""
Room Tools - Business Logic for Room Operations (Direct DB)

This file queries Supabase DIRECTLY instead of calling the FastAPI backend.
The FastAPI server is NOT running in the deployed container,
so HTTP calls to localhost:8000 will always fail.
"""

import traceback
from sqlalchemy import select

from backend.database.schemas import RoomType
from backend.database.connection import get_session_factory, ensure_tables_created

# Track initialization
_db_initialized = False


async def _ensure_db_ready():
    """Ensure database tables exist before first operation."""
    global _db_initialized
    if not _db_initialized:
        await ensure_tables_created()
        _db_initialized = True


async def _seed_room_types_if_empty(session):
    """Seed default room types if the room_types table is empty."""
    result = await session.execute(select(RoomType))
    existing = result.scalars().all()
    if existing:
        return

    print("[INFO] Seeding default room types...")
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


async def get_all_room_types(filter_type: str = "all") -> dict:
    """
    Get all available room types directly from Supabase.
    """
    try:
        await _ensure_db_ready()
        async_session_factory = get_session_factory()
        async with async_session_factory() as session:
            # Seed room types if empty
            await _seed_room_types_if_empty(session)

            result = await session.execute(select(RoomType))
            room_types_objs = result.scalars().all()

            # Convert to list of dicts
            room_types = []
            for r in room_types_objs:
                room_types.append({
                    "name": r.name,
                    "type": r.name,
                    "code": r.code,
                    "rate_per_night": float(r.rate_per_night),
                    "description": r.description,
                    "max_guests": r.max_guests,
                    "amenities": r.amenities or [],
                    "total_rooms": r.total_rooms,
                })

            # Apply filter
            if filter_type.lower() == "budget":
                room_types = [r for r in room_types if r["rate_per_night"] <= 150]
            elif filter_type.lower() == "premium":
                room_types = [r for r in room_types if r["rate_per_night"] > 150]

            rates_message = ", ".join([f"{r['name']} at ${r['rate_per_night']}" for r in room_types])

            return {
                "room_types": room_types,
                "message": f"We have {rates_message} per night."
            }

    except Exception as e:
        print(f"[ERROR] get_all_room_types FAILED: {e}")
        traceback.print_exc()
        return _fallback_room_types(filter_type)


def _fallback_room_types(filter_type: str) -> dict:
    """Fallback room types when DB is not available."""
    room_types = [
        {"name": "Standard Room", "type": "Standard Room", "rate_per_night": 120, "description": "Comfortable room, 300 sq ft"},
        {"name": "Deluxe Room", "type": "Deluxe Room", "rate_per_night": 150, "description": "Spacious room with views, 400 sq ft"},
        {"name": "Junior Suite", "type": "Junior Suite", "rate_per_night": 220, "description": "Suite with living area, 550 sq ft"},
        {"name": "Executive Suite", "type": "Executive Suite", "rate_per_night": 350, "description": "Premium suite, 800 sq ft"},
        {"name": "Family Room", "type": "Family Room", "rate_per_night": 250, "description": "Large family room, 600 sq ft"}
    ]

    if filter_type.lower() == "budget":
        room_types = [r for r in room_types if r["rate_per_night"] <= 150]
    elif filter_type.lower() == "premium":
        room_types = [r for r in room_types if r["rate_per_night"] > 150]

    return {
        "room_types": room_types,
        "message": "We have Standard Rooms at $120, Deluxe Rooms at $150, Suites from $220 per night."
    }


async def get_hotel_information(info_type: str = "all") -> dict:
    """
    Get hotel information.
    This is static data so no DB call needed.
    """
    hotel_info = {
        "hotel_name": "Grand Hotel",
        "address": "123 Main Street, Downtown, City 12345",
        "phone": "+1-555-HOTEL-00",
        "check_in_time": "3:00 PM",
        "check_out_time": "11:00 AM",
        "early_check_in_fee": 50,
        "late_check_out_fee": 50,
        "parking_self": 15,
        "parking_valet": 25,
        "cancellation_policy": "Free cancellation up to 24 hours before check-in",
        "tax_rate": 12.5
    }

    if info_type.lower() == "timings":
        return {
            "check_in_time": hotel_info["check_in_time"],
            "check_out_time": hotel_info["check_out_time"],
            "message": f"Check-in is at {hotel_info['check_in_time']} and checkout is at {hotel_info['check_out_time']}."
        }
    elif info_type.lower() == "location":
        return {
            "hotel_name": hotel_info["hotel_name"],
            "address": hotel_info["address"],
            "phone": hotel_info["phone"],
            "message": f"We are located at {hotel_info['address']}."
        }
    elif info_type.lower() == "policies":
        return {
            "cancellation_policy": hotel_info["cancellation_policy"],
            "parking_self": hotel_info["parking_self"],
            "parking_valet": hotel_info["parking_valet"],
            "message": hotel_info["cancellation_policy"]
        }

    hotel_info["message"] = f"Check-in is at {hotel_info['check_in_time']} and checkout is at {hotel_info['check_out_time']}. {hotel_info['cancellation_policy']}."
    return hotel_info
