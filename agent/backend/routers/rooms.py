"""
Room API Routes - FastAPI Endpoints for Room Operations

GET /rooms/types - List all room types with amenities and pricing
GET /rooms/availability - Check room availability for specific dates
GET /rooms/info - Get general hotel information
"""

from fastapi import APIRouter, Depends
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from backend.database.connection import get_db_session
from backend.database.schemas import RoomType

router = APIRouter(prefix="/rooms", tags=["Rooms"])

# Default room type seed data (inserted when DB is empty)
DEFAULT_ROOM_TYPES = [
    {
        "name": "Standard Room",
        "code": "STD",
        "rate_per_night": 120.00,
        "description": "Comfortable room with modern amenities, 300 sq ft",
        "max_guests": 3,
        "amenities": ["WiFi", "TV", "Safe", "Coffee Maker"],
        "total_rooms": 20
    },
    {
        "name": "Deluxe Room",
        "code": "DLX",
        "rate_per_night": 150.00,
        "description": "Spacious room with premium views, 400 sq ft",
        "max_guests": 3,
        "amenities": ["WiFi", "TV", "Safe", "Coffee Maker", "Bathrobe", "Work Desk"],
        "total_rooms": 20
    },
    {
        "name": "Junior Suite",
        "code": "STE-J",
        "rate_per_night": 220.00,
        "description": "Luxurious suite with separate living area, 550 sq ft",
        "max_guests": 3,
        "amenities": ["WiFi", "TV", "Safe", "Living Area", "Mini Bar"],
        "total_rooms": 6
    },
    {
        "name": "Executive Suite",
        "code": "STE-E",
        "rate_per_night": 350.00,
        "description": "Premium suite with panoramic city views, 800 sq ft",
        "max_guests": 4,
        "amenities": ["WiFi", "TV", "Safe", "Living Area", "Dining Table", "Kitchenette"],
        "total_rooms": 3
    },
    {
        "name": "Family Room",
        "code": "FAM",
        "rate_per_night": 250.00,
        "description": "Large room perfect for families, 600 sq ft",
        "max_guests": 5,
        "amenities": ["WiFi", "TV", "Safe", "Extra Beds", "Kids Pack"],
        "total_rooms": 1
    }
]


@router.get("/types")
async def get_room_types(filter_type: str = "all", db: AsyncSession = Depends(get_db_session)):
    """Get all available room types with descriptions and pricing."""
    
    # Check if room types exist in DB, if not seed defaults
    result = await db.execute(select(func.count()).select_from(RoomType))
    count = result.scalar()
    
    if count == 0:
        for r_data in DEFAULT_ROOM_TYPES:
            new_type = RoomType(**r_data)
            db.add(new_type)
        await db.commit()
        
        result = await db.execute(select(RoomType))
        room_types_objs = result.scalars().all()
    else:
        result = await db.execute(select(RoomType))
        room_types_objs = result.scalars().all()
    
    # Convert to list of dicts
    room_types = []
    for r in room_types_objs:
        room_types.append({
            "id": r.id,
            "name": r.name,
            "code": r.code,
            "rate": float(r.rate_per_night),
            "rate_per_night": float(r.rate_per_night),
            "description": r.description,
            "max_guests": r.max_guests,
            "amenities": r.amenities or [],
            "total_rooms": r.total_rooms,
            # Keep "type" for backward compatibility with voice agent
            "type": r.name,
        })
    
    # Apply filter
    if filter_type.lower() == "budget":
        room_types = [r for r in room_types if r["rate_per_night"] <= 150]
    elif filter_type.lower() == "premium":
        room_types = [r for r in room_types if r["rate_per_night"] > 150]
    
    rates_message = ", ".join([f"{r['name']} at ${r['rate_per_night']}" for r in room_types])
    
    return {
        "room_types": room_types,
        "count": len(room_types),
        "message": f"We have {rates_message} per night."
    }


@router.get("/availability")
async def check_availability(
    check_in: str,
    check_out: str,
    room_type: str = "any",
    guests: str = "2",
    db: AsyncSession = Depends(get_db_session)
):
    """Check room availability for given dates."""
    
    # TODO: Implement actual availability logic based on bookings count vs total_rooms
    # For now, return all matching room types as available
    
    if room_type.lower() == "any":
        result = await db.execute(select(RoomType))
    else:
        result = await db.execute(
            select(RoomType).where(func.lower(RoomType.code) == room_type.upper())
        )
    
    rooms_objs = result.scalars().all()
    
    # Convert to list of dicts
    rooms = []
    for r in rooms_objs:
        rooms.append({
            "id": r.id,
            "name": r.name,
            "type": r.name,       # backward compat
            "code": r.code,
            "rate": float(r.rate_per_night),
            "rate_per_night": float(r.rate_per_night),
            "description": r.description,
            "max_guests": r.max_guests,
            "amenities": r.amenities or [],
            "total_rooms": r.total_rooms,
        })
    
    # If no rooms found, seed defaults and retry
    if not rooms:
        rooms = DEFAULT_ROOM_TYPES
        if room_type.lower() != "any":
            rooms = [r for r in rooms if room_type.lower() in r["name"].lower()]
    
    return {
        "available": True,
        "check_in": check_in,
        "check_out": check_out,
        "rooms": rooms,
        "message": f"We have rooms available from {check_in} to {check_out}."
    }


@router.get("/info")
async def get_hotel_info(info_type: str = "all"):
    """Get general hotel information."""
    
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
