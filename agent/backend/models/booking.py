"""
Pydantic Models - RoomiAI Request/Response Schemas

This file defines Pydantic models for API request/response validation.
These schemas are independent of the PostgreSQL database backend.
"""

from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, date
from enum import Enum


# ============================================
# Enums
# ============================================
class RoomTypeEnum(str, Enum):
    STANDARD = "standard"
    DELUXE = "deluxe"
    SUITE = "suite"
    EXECUTIVE = "executive"
    FAMILY = "family"


class BookingStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CHECKED_IN = "checked_in"
    CHECKED_OUT = "checked_out"
    CANCELLED = "cancelled"


# ============================================
# Room Models
# ============================================
class RoomTypeModel(BaseModel):
    id: int
    name: str
    code: str
    rate_per_night: float
    description: str
    max_guests: int
    amenities: List[str]
    total_rooms: int = 0


class AvailabilityRequest(BaseModel):
    check_in: str
    check_out: str
    room_type: str = "any"
    guests: int = 2


class AvailabilityResponse(BaseModel):
    available: bool
    check_in: str
    check_out: str
    rooms: List[dict]
    message: str


# ============================================
# Guest Models
# ============================================
class GuestCreate(BaseModel):
    first_name: str
    last_name: str
    email: str
    phone: str


class GuestResponse(BaseModel):
    id: int
    first_name: str
    last_name: str
    email: str
    phone: str
    created_at: datetime


# ============================================
# Booking Models
# ============================================
class BookingCreate(BaseModel):
    guest_name: str
    check_in: str          # Will be parsed to date by the router
    check_out: str         # Will be parsed to date by the router
    room_type: str         # Room type name/code — router resolves to room_type_id
    phone: str
    email: str
    guests: int = 2
    # Comma-separated service codes/names (e.g. "BREAKFAST,LAUNDRY") or empty.
    services: str = ""


class BookingResponse(BaseModel):
    success: bool
    confirmation_number: str
    guest_name: str
    check_in: str
    check_out: str
    nights: int
    room_type: str
    rate_per_night: float
    room_total: float
    services: List[dict] = []           # Service line items attached to this booking
    services_total: float = 0.0         # Sum of service line_totals
    taxes: float
    grand_total: float
    status: str = "confirmed"
    message: str


class BookingInDB(BaseModel):
    confirmation_number: str
    guest_name: str
    email: str
    phone: str
    check_in: str          # Returned as string for API compatibility
    check_out: str
    nights: int
    room_type: str         # Resolved room type name
    room_type_id: int
    num_guests: int
    rate_per_night: float
    room_total: float
    services_total: float = 0.0
    taxes: float
    grand_total: float
    status: str
    created_at: datetime
    updated_at: Optional[datetime] = None


class CancelBookingRequest(BaseModel):
    confirmation_number: str
    reason: str = ""


class CancelBookingResponse(BaseModel):
    success: bool
    confirmation_number: str
    cancellation_reference: str
    refund_eligible: bool
    message: str


# ============================================
# Booking Update Models
# ============================================
class BookingUpdateRequest(BaseModel):
    """Partial update request - only include fields to be changed."""
    check_in: Optional[str] = None
    check_out: Optional[str] = None
    room_type: Optional[str] = None
    guests: Optional[int] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    guest_name: Optional[str] = None

    class Config:
        json_schema_extra = {
            "example": {
                "check_out": "2026-04-18",
                "room_type": "deluxe",
                "guest_name": "John Doe",
            }
        }


class BookingUpdateResponse(BaseModel):
    success: bool
    confirmation_number: str
    message: str
    changes: dict  # Shows what changed: {"field": "old_value → new_value"}
    old_total: Optional[float] = None  # Previous grand_total if pricing changed
    new_total: Optional[float] = None  # New grand_total if pricing changed
    booking: Optional[BookingInDB] = None  # Full updated booking details
