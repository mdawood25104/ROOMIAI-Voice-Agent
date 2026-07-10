"""
Services API Routes - Pre-Reservation Add-on Services

GET /services            - List the active services catalog (Breakfast, Laundry, Pet-Friendly).
GET /services/{code}     - Look up a single service by its code (e.g., BREAKFAST).

These endpoints expose the same catalog the voice agent uses, so the
frontend can render it and the API stays a single source of truth.
"""

from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database.connection import get_db_session
from backend.database.schemas import Service

router = APIRouter(prefix="/services", tags=["Services"])


def _serialize(svc: Service) -> dict:
    return {
        "id": svc.id,
        "name": svc.name,
        "code": svc.code,
        "description": svc.description,
        "price": float(svc.price),
        "billing_type": svc.billing_type,
        "active": svc.active,
    }


@router.get("/")
async def list_services(db: AsyncSession = Depends(get_db_session)):
    """Return all active pre-reservation services."""
    result = await db.execute(
        select(Service).where(Service.active == True)  # noqa: E712
    )
    services = result.scalars().all()
    return {"services": [_serialize(s) for s in services]}


@router.get("/{code}")
async def get_service(code: str, db: AsyncSession = Depends(get_db_session)):
    """Look up a service by its code (case-insensitive)."""
    result = await db.execute(
        select(Service).where(func.upper(Service.code) == code.upper())
    )
    svc = result.scalar_one_or_none()
    if not svc:
        raise HTTPException(status_code=404, detail=f"Service '{code}' not found")
    return _serialize(svc)
