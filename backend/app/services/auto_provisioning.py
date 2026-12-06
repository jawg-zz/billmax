"""Best-effort auto-provisioning helpers for subscriptions.

These helpers are intentionally defensive: they are called from request handlers
as a side effect, so any provisioning failure must be logged and swallowed rather
than changing the HTTP result for the subscription create/update request.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.logging_config import get_logger
from app.models.router import Router
from app.models.settings import OrgSettings
from app.models.subscription import Subscription
from app.services.audit_service import log_audit
from app.services.provisioning_service import (
    provision_subscription,
    restore_subscription,
    suspend_subscription,
)

logger = get_logger("auto_provisioning")

_PROVISIONABLE_ROUTER_TYPES = {"mikrotik_routeros", "freeradius"}


def _supports_provisioning(router_type: str | None) -> bool:
    return (router_type or "") in _PROVISIONABLE_ROUTER_TYPES


async def _provisioning_config(
    db: AsyncSession, organization_id: uuid.UUID
) -> dict[str, Any]:
    result = await db.execute(
        select(OrgSettings).where(OrgSettings.organization_id == organization_id)
    )
    row = result.scalar_one_or_none()

    # Import lazily to avoid a service -> API import cycle at module load time.
    from app.api.v1.settings import _resolved_config

    resolved = _resolved_config(row.config if row else None)
    provisioning = resolved.get("provisioning")
    return provisioning if isinstance(provisioning, dict) else {}


async def auto_provision_enabled(
    db: AsyncSession, organization_id: uuid.UUID
) -> bool:
    config = await _provisioning_config(db, organization_id)
    return bool(config.get("auto_provision", False))


async def auto_sync_enabled(db: AsyncSession, organization_id: uuid.UUID) -> bool:
    config = await _provisioning_config(db, organization_id)
    return bool(config.get("auto_sync_status", True))


async def _resolve_router(
    db: AsyncSession, sub: Subscription
) -> uuid.UUID | None:
    if sub.router_id:
        return sub.router_id

    result = await db.execute(
        select(Router).where(
            Router.organization_id == sub.organization_id,
            Router.is_active.is_(True),
        )
    )
    routers = list(result.scalars().all())
    if len(routers) == 1:
        return routers[0].id
    return None


async def maybe_auto_provision(
    db: AsyncSession, sub: Subscription
) -> dict[str, Any] | None:
    """Provision a newly created subscription when the org opted in."""
    sub_id = sub.id
    organization_id = sub.organization_id
    try:
        if not await auto_provision_enabled(db, organization_id):
            return None

        router_id = await _resolve_router(db, sub)
        if not router_id:
            return None

        router = await db.get(Router, router_id)
        if router is not None and not _supports_provisioning(router.type):
            logger.info(
                "Skipping auto-provisioning for subscription %s: router %s "
                "type '%s' supports monitoring only",
                sub_id,
                router_id,
                router.type,
            )
            return None

        if not sub.router_id:
            sub.router_id = router_id
            await db.commit()
            await db.refresh(sub)

        try:
            result = await provision_subscription(db, sub_id, organization_id)
        except Exception as exc:  # provisioning must never break the request
            logger.exception(
                "Auto-provisioning failed for subscription %s", sub_id
            )
            try:
                await db.rollback()
                # Rollback expires loaded objects; reload so the response
                # serialisation after this helper does not trigger lazy IO.
                await db.refresh(sub)
            except Exception:  # pragma: no cover - defensive
                logger.exception("Failed to rollback after provisioning error")
            result = {"success": False, "error": str(exc)}

        await log_audit(
            db,
            organization_id=organization_id,
            action="provision",
            resource_type="subscription",
            resource_id=str(sub_id),
            new_values={
                "router_id": str(router_id),
                "success": bool(result.get("success")),
                "username": result.get("username"),
                "error": result.get("error"),
            },
        )
        await db.commit()
        return result
    except Exception:  # pragma: no cover - defensive catch-all
        logger.exception(
            "Unexpected error during auto-provisioning for subscription %s",
            sub_id,
        )
        try:
            await db.rollback()
            await db.refresh(sub)
        except Exception:
            logger.exception("Failed to rollback after auto-provisioning error")
        return None


async def maybe_auto_sync_status(
    db: AsyncSession,
    sub: Subscription,
    old_status: str | None,
    new_status: str | None,
) -> dict[str, Any] | None:
    """Suspend/restore the router side when a subscription status changes."""
    sub_id = sub.id
    organization_id = sub.organization_id
    try:
        if old_status == new_status or new_status is None:
            return None
        if not await auto_sync_enabled(db, organization_id):
            return None

        if new_status == "suspended":
            return await suspend_subscription(db, sub_id, organization_id)
        if new_status == "active":
            return await restore_subscription(db, sub_id, organization_id)
        return None
    except Exception:  # pragma: no cover - status sync is best effort
        logger.exception(
            "Auto status sync failed for subscription %s (%s -> %s)",
            sub_id,
            old_status,
            new_status,
        )
        try:
            await db.rollback()
            await db.refresh(sub)
        except Exception:
            logger.exception("Failed to rollback after status sync error")
        return None