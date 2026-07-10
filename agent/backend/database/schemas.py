"""
Database Schemas - RoomiAI PostgreSQL Models

This file defines the SQLAlchemy ORM models for PostgreSQL.
All tables use proper foreign keys, correct data types, and indexes.

Tables:
  room_types        - Hotel room categories with pricing and capacity.
  guests            - Guest profiles.
  bookings          - Reservations (active and cancelled).
  services          - Catalog of pre-reservation add-on services
                      (Breakfast, Laundry, Pet-Friendly).
  booking_services  - Join table: which services were attached to a booking,
                      with computed line totals.
"""

from sqlalchemy import (
    Column, Integer, String, Text, Date, DateTime, DECIMAL,
    ARRAY, ForeignKey, Index, Boolean, func
)
from sqlalchemy.orm import relationship
from backend.database.connection import Base


class RoomType(Base):
    """Hotel room categories with pricing and amenities."""
    __tablename__ = "room_types"

    id = Column(Integer, primary_key=True)
    name = Column(String(50), nullable=False)                   # "Standard Room", "Deluxe Room", etc.
    code = Column(String(10), unique=True, nullable=False)      # "STD", "DLX", "STE-J", etc.
    rate_per_night = Column(DECIMAL(10, 2), nullable=False)     # Nightly rate in USD
    description = Column(Text)
    max_guests = Column(Integer, nullable=False)
    amenities = Column(ARRAY(String))
    total_rooms = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())

    # Relationships
    bookings = relationship("Booking", back_populates="room_type_rel")


class Guest(Base):
    """Guest profiles with contact information."""
    __tablename__ = "guests"

    id = Column(Integer, primary_key=True)
    first_name = Column(String(100))
    last_name = Column(String(100))
    email = Column(String(200), unique=True)
    phone = Column(String(50))
    created_at = Column(DateTime, server_default=func.now())

    # Relationships
    bookings = relationship("Booking", back_populates="guest_rel")


class Service(Base):
    """
    Pre-reservation add-on services catalog.

    billing_type controls how a service line total is computed:
      per_booking          -> price                                (one-time flat)
      per_night            -> price * nights
      per_person_per_night -> price * num_guests * nights
    """
    __tablename__ = "services"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    code = Column(String(20), unique=True, nullable=False)        # "BREAKFAST", "LAUNDRY", "PET"
    description = Column(Text)
    price = Column(DECIMAL(10, 2), nullable=False)
    billing_type = Column(String(30), nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, server_default=func.now())

    # Relationships
    booking_services = relationship("BookingService", back_populates="service_rel")


class Booking(Base):
    """Core reservations table - handles active and cancelled bookings."""
    __tablename__ = "bookings"

    id = Column(Integer, primary_key=True)
    confirmation_number = Column(String(50), unique=True, nullable=False)

    # Guest info (denormalized name/email/phone for quick access + FK for profile)
    guest_id = Column(Integer, ForeignKey("guests.id"), nullable=True)
    guest_name = Column(String(200), nullable=False)
    email = Column(String(200))
    phone = Column(String(50))

    # Stay details
    check_in = Column(Date, nullable=False)
    check_out = Column(Date, nullable=False)
    nights = Column(Integer, nullable=False)

    # Room
    room_type_id = Column(Integer, ForeignKey("room_types.id"), nullable=False)
    num_guests = Column(Integer, default=2)

    # Pricing
    rate_per_night = Column(DECIMAL(10, 2))
    room_total = Column(DECIMAL(10, 2))
    services_total = Column(DECIMAL(10, 2), default=0)            # Sum of all add-on services
    taxes = Column(DECIMAL(10, 2))
    grand_total = Column(DECIMAL(10, 2))

    status = Column(String(20), default='confirmed')

    # Cancellation
    cancellation_reference = Column(String(100))
    cancellation_reason = Column(Text)
    cancelled_at = Column(DateTime)

    # Timestamps
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    # Relationships
    room_type_rel = relationship("RoomType", back_populates="bookings")
    guest_rel = relationship("Guest", back_populates="bookings")
    booking_services = relationship(
        "BookingService",
        back_populates="booking_rel",
        cascade="all, delete-orphan",
    )

    # Indexes for frequent queries
    __table_args__ = (
        Index("ix_bookings_status", "status"),
        Index("ix_bookings_guest_name", "guest_name"),
        Index("ix_bookings_email", "email"),
        # Speeds up the availability overlap query (room_type_id + date range)
        Index("ix_bookings_room_type_dates", "room_type_id", "check_in", "check_out"),
    )


class BookingService(Base):
    """
    Services attached to a booking at reservation time, with computed line totals.

    line_total is computed once at booking creation based on the service's
    billing_type, so historical bookings keep their original pricing even
    if a service's price changes later.
    """
    __tablename__ = "booking_services"

    id = Column(Integer, primary_key=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=False)
    service_id = Column(Integer, ForeignKey("services.id"), nullable=False)
    quantity = Column(Integer, default=1)              # # of guests for per-person services, else 1
    nights = Column(Integer, default=1)                # nights for per-night services, else 1
    unit_price = Column(DECIMAL(10, 2), nullable=False)
    line_total = Column(DECIMAL(10, 2), nullable=False)
    created_at = Column(DateTime, server_default=func.now())

    # Relationships
    booking_rel = relationship("Booking", back_populates="booking_services")
    service_rel = relationship("Service", back_populates="booking_services")
