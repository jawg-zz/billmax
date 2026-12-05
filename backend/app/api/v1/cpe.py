import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import AnyStaff
from app.models.cpe_device import CpeDevice
from app.models.user import User
from app.schemas.cpe_diagnostics import CpeDiagnosticsRead, CpePingRead
from app.services import cpe_diagnostics_service

router = APIRouter(prefix="/cpe", tags=["cpe-diagnostics"])


async def _get_device(
    device_id: uuid.UUID, db: AsyncSession, user: User
) -> CpeDevice:
    result = await db.execute(
        select(CpeDevice).where(
            CpeDevice.id == device_id,
            CpeDevice.organization_id == user.organization_id,
        )
    )
    device = result.scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=404, detail="CPE device not found")
    return device


@router.get("/{device_id}/diagnostics", response_model=CpeDiagnosticsRead)
async def get_cpe_diagnostics(
    device_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AnyStaff),
):
    device = await _get_device(device_id, db, user)
    return await cpe_diagnostics_service.run_diagnostics(
        db, user.organization_id, device=device
    )


@router.post("/{device_id}/ping", response_model=CpePingRead)
async def ping_cpe_device(
    device_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AnyStaff),
):
    device = await _get_device(device_id, db, user)
    return await cpe_diagnostics_service.run_ping(
        db, user.organization_id, device=device
    )
