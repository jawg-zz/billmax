"""Best-effort persistence of router connection health.

Health tracking must never turn a successful provisioning call into a failure,
so every write is wrapped and failures are logged rather than raised.
"""

from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.logging_config import get_logger
from app.models.router import Router

logger = get_logger("router_health")


async def record_router_health(
    db: AsyncSession,
    router: Router | None,
    success: bool,
    error: str | None = None,
) -> None:
    """Record the latest connection result for a router. Never raises."""
    if router is None:
        return
    try:
        router.last_status = "online" if success else "offline"
        router.last_error = (
            None if success else (str(error)[:2000] if error else "Connection failed")
        )
        if success:
            router.last_seen_at = datetime.now(timezone.utc)
        await db.commit()
    except Exception:  # pragma: no cover - defensive, DB failure must not bubble
        logger.exception("Failed to record health for router %s", router.id)
        try:
            await db.rollback()
        except Exception:
            logger.exception("Failed to rollback router health update")


async def record_provisioning_health(
    db: AsyncSession,
    router: Router | None,
    results: list[dict],
) -> None:
    """Derive health from provisioning backend results and persist it."""
    if router is None or not results:
        return
    if not any(item.get("backend") == "routeros" for item in results):
        return

    success = all(
        bool(item.get("result", {}).get("success")) for item in results
    )
    error = None
    if not success:
        error = next(
            (
                item["result"].get("error")
                for item in results
                if not item.get("result", {}).get("success")
                and item.get("result", {}).get("error")
            ),
            "Provisioning failed",
        )
    await record_router_health(db, router, success, error)
