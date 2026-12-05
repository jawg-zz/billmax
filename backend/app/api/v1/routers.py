import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.dependencies import AdminOnly, AnyStaff
from app.models.router import Router
from app.models.user import User
from app.provisioning.routeros import MikroTikBackend, MockMikroTikBackend
from app.schemas.router import (
    RouterCreate,
    RouterRead,
    RouterTestConnectionResponse,
    RouterUpdate,
)
from app.services.audit_service import log_audit
from app.utils.security import decrypt_secret, encrypt_secret

router = APIRouter(prefix="/routers", tags=["routers"])


@router.get("", response_model=list[RouterRead])
async def list_routers(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AnyStaff),
):
    query = (
        select(Router)
        .where(Router.organization_id == user.organization_id)
        .order_by(Router.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(query)
    return list(result.scalars().all())


@router.post("", response_model=RouterRead, status_code=201)
async def create_router(
    data: RouterCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    # Handle password encryption
    password_plain = data.password
    encrypted = data.password_encrypted
    if password_plain:
        encrypted = encrypt_secret(password_plain)

    router_obj = Router(
        organization_id=user.organization_id,
        name=data.name,
        ip_address=data.ip_address,
        api_port=data.api_port,
        username=data.username,
        password_encrypted=encrypted,
        secret=data.secret,
        type=data.type,
        location=data.location,
        is_active=data.is_active,
    )
    db.add(router_obj)
    await db.commit()
    await db.refresh(router_obj)

    await log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="create",
        resource_type="router",
        resource_id=str(router_obj.id),
        new_values={"name": router_obj.name, "ip_address": router_obj.ip_address},
    )
    return router_obj


@router.get("/{router_id}", response_model=RouterRead)
async def get_router(
    router_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AnyStaff),
):
    result = await db.execute(
        select(Router).where(
            Router.id == router_id,
            Router.organization_id == user.organization_id,
        )
    )
    router_obj = result.scalar_one_or_none()
    if not router_obj:
        raise HTTPException(status_code=404, detail="Router not found")
    return router_obj


@router.put("/{router_id}", response_model=RouterRead)
async def update_router(
    router_id: uuid.UUID,
    data: RouterUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    result = await db.execute(
        select(Router).where(
            Router.id == router_id,
            Router.organization_id == user.organization_id,
        )
    )
    router_obj = result.scalar_one_or_none()
    if not router_obj:
        raise HTTPException(status_code=404, detail="Router not found")

    update_dict = data.model_dump(exclude_unset=True)
    if "password" in update_dict:
        raw_pw = update_dict.pop("password")
        if raw_pw:
            router_obj.password_encrypted = encrypt_secret(raw_pw)

    for field, value in update_dict.items():
        setattr(router_obj, field, value)

    await db.commit()
    await db.refresh(router_obj)

    await log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="update",
        resource_type="router",
        resource_id=str(router_obj.id),
        new_values=data.model_dump(exclude_unset=True, exclude={"password"}),
    )
    return router_obj


@router.delete("/{router_id}", status_code=204)
async def delete_router(
    router_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    result = await db.execute(
        select(Router).where(
            Router.id == router_id,
            Router.organization_id == user.organization_id,
        )
    )
    router_obj = result.scalar_one_or_none()
    if not router_obj:
        raise HTTPException(status_code=404, detail="Router not found")

    await log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="delete",
        resource_type="router",
        resource_id=str(router_obj.id),
    )
    await db.delete(router_obj)
    await db.commit()


@router.post("/{router_id}/test-connection", response_model=RouterTestConnectionResponse)
async def test_router_connection(
    router_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AdminOnly),
):
    result = await db.execute(
        select(Router).where(
            Router.id == router_id,
            Router.organization_id == user.organization_id,
        )
    )
    router_obj = result.scalar_one_or_none()
    if not router_obj:
        raise HTTPException(status_code=404, detail="Router not found")

    password = decrypt_secret(router_obj.password_encrypted)
    if router_obj.type == "mikrotik_routeros":
        if settings.PROVISIONING_BACKEND == "routeros" and not settings.DEBUG:
            backend = MikroTikBackend(
                host=router_obj.ip_address,
                port=router_obj.api_port,
                username=router_obj.username,
                password=password,
            )
        else:
            backend = MockMikroTikBackend(
                host=router_obj.ip_address,
                port=router_obj.api_port,
                username=router_obj.username,
                password=password,
            )
        test_res = await backend.test_connection()
        return RouterTestConnectionResponse(
            success=test_res.get("success", False),
            message=test_res.get("message", "Test completed"),
            details=test_res,
        )
    elif router_obj.type == "freeradius":
        return RouterTestConnectionResponse(
            success=True,
            message=f"RADIUS host {router_obj.ip_address}:{router_obj.api_port} configured",
            details={"type": "freeradius", "ip": router_obj.ip_address},
        )
    else:
        return RouterTestConnectionResponse(
            success=True,
            message=f"Router device {router_obj.name} ({router_obj.type}) is configured",
            details={"type": router_obj.type, "ip": router_obj.ip_address},
        )
