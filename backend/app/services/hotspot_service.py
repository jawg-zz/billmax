"""Prepaid hotspot / Wi-Fi voucher lifecycle.

Vouchers are generated in batches by staff, redeemed by end users, and can be
purchased by the public through an M-Pesa STK push.  A completed hotspot
payment carries a ``hotspot_purchase`` descriptor in ``raw_request`` which this
module turns into a fresh, unused voucher linked to the M-Pesa transaction.
"""

import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.logging_config import get_logger
from app.models.hotspot import HotspotVoucher
from app.models.mpesa import MpesaTransaction
from app.models.notification import Notification
from app.models.router import Router
from app.models.settings import OrgSettings
from app.provisioning.routeros import MikroTikBackend
from app.services.sms_service import (
    get_sms_config,
    is_sms_enabled,
    send_sms_via_config,
)
from app.utils.security import decrypt_secret

logger = get_logger("services.hotspot")

# Ambiguous characters (0/O, 1/I) are excluded so codes are easy to read aloud.
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
MAX_BATCH_SIZE = 500

SMS_SUBJECT = "Hotspot voucher"

# Kenyan market defaults used when an organization has not configured plans.
KENYAN_HOTSPOT_PLANS: list[dict] = [
    {
        "id": "1h",
        "name": "1 Hour",
        "description": "1 hour of internet access",
        "price": 20.0,
        "data_limit_mb": None,
        "time_limit_minutes": 60,
        "prefix": None,
    },
    {
        "id": "3h",
        "name": "3 Hours",
        "description": "3 hours of internet access",
        "price": 50.0,
        "data_limit_mb": None,
        "time_limit_minutes": 180,
        "prefix": None,
    },
    {
        "id": "1d",
        "name": "1 Day",
        "description": "1 day of internet access",
        "price": 100.0,
        "data_limit_mb": None,
        "time_limit_minutes": 1440,
        "prefix": None,
    },
    {
        "id": "7d",
        "name": "1 Week",
        "description": "1 week of internet access",
        "price": 300.0,
        "data_limit_mb": None,
        "time_limit_minutes": 10080,
        "prefix": None,
    },
]


class HotspotVoucherError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def normalize_code(code: str) -> str:
    return (code or "").strip().upper()


def normalize_phone(phone: str | None) -> str:
    """Normalise a Kenyan phone number to the ``254...`` form.

    Accepts ``0712345678``, ``+254712345678`` and ``254712345678`` (also with
    spaces or punctuation).  Returns an empty string when nothing remains.
    """
    cleaned = "".join(c for c in (phone or "") if c.isdigit())
    if not cleaned:
        return ""
    if cleaned.startswith("254"):
        return cleaned
    if cleaned.startswith("0"):
        return "254" + cleaned[1:]
    return "254" + cleaned


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (value or "").strip().lower()).strip("-")
    return slug or "plan"


def normalize_plan(plan: dict) -> dict:
    """Coerce a configured or default plan into the public plan shape."""
    name = str(plan.get("name") or plan.get("plan_name") or "Hotspot")
    raw_id = plan.get("id") or plan.get("plan_id")
    plan_id = str(raw_id) if raw_id not in (None, "") else _slugify(name)

    price = plan.get("price")
    try:
        price = float(price) if price is not None else None
    except (TypeError, ValueError):
        price = None

    def _as_int(value):
        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    return {
        "id": plan_id,
        "name": name,
        "description": plan.get("description"),
        "price": price,
        "data_limit_mb": _as_int(plan.get("data_limit_mb")),
        "time_limit_minutes": _as_int(plan.get("time_limit_minutes")),
        "prefix": plan.get("prefix"),
    }


def format_duration(minutes: int | None) -> str | None:
    if not minutes or minutes <= 0:
        return None
    if minutes % 10080 == 0:
        weeks = minutes // 10080
        return f"{weeks} week" if weeks == 1 else f"{weeks} weeks"
    if minutes % 1440 == 0:
        days = minutes // 1440
        return f"{days} day" if days == 1 else f"{days} days"
    if minutes % 60 == 0:
        hours = minutes // 60
        return f"{hours} hour" if hours == 1 else f"{hours} hours"
    return f"{minutes} minute" if minutes == 1 else f"{minutes} minutes"


def voucher_sms_message(voucher: HotspotVoucher) -> str:
    duration = format_duration(voucher.time_limit_minutes)
    validity = f"Valid {duration}." if duration else "Valid until used."
    return (
        f"BillMax WiFi: {voucher.plan_name} voucher {voucher.code}. "
        f"{validity} Connect and enter the code."
    )


async def send_voucher_sms(
    db: AsyncSession,
    voucher: HotspotVoucher,
    recipient: str,
    *,
    config: dict | None = None,
) -> tuple[bool, str | None, str]:
    """Send a voucher SMS and record a Notification row.

    Returns ``(sent, error, provider)``.  When SMS is disabled nothing is sent
    and no Notification row is written.  The caller owns the transaction.
    """
    if config is None:
        config = await get_sms_config(db, voucher.organization_id)
    provider = str(config.get("provider") or "generic_http")
    if not is_sms_enabled(config):
        return False, "SMS is not configured or enabled", provider

    message = voucher_sms_message(voucher)
    sent, error = await send_sms_via_config(config, recipient, message)

    db.add(
        Notification(
            organization_id=voucher.organization_id,
            customer_id=voucher.customer_id,
            recipient=recipient,
            subject=SMS_SUBJECT,
            body=message,
            channel="sms",
            status="sent" if sent else "failed",
            sent_at=datetime.now(timezone.utc) if sent else None,
            error_message=error,
        )
    )
    return sent, error, provider


def generate_code(prefix: str | None = None, length: int = CODE_LENGTH) -> str:
    core = "".join(secrets.choice(CODE_ALPHABET) for _ in range(length))
    if prefix:
        cleaned = re.sub(r"[^A-Za-z0-9-]", "", prefix).upper()[:12].strip("-")
        if cleaned:
            return f"{cleaned}-{core}"
    return core


async def _code_exists(db: AsyncSession, code: str) -> bool:
    result = await db.execute(select(HotspotVoucher.id).where(HotspotVoucher.code == code))
    return result.scalar_one_or_none() is not None


async def _unique_code(
    db: AsyncSession, prefix: str | None, used: set[str] | None = None
) -> str:
    used = used if used is not None else set()
    for _ in range(50):
        code = generate_code(prefix)
        if code in used:
            continue
        if not await _code_exists(db, code):
            return code
    raise HotspotVoucherError("Could not generate a unique voucher code", 500)


async def generate_voucher_batch(
    db: AsyncSession,
    organization_id: uuid.UUID,
    *,
    count: int,
    price: float,
    plan_name: str = "Hotspot",
    data_limit_mb: int | None = None,
    time_limit_minutes: int | None = None,
    prefix: str | None = None,
) -> tuple[uuid.UUID, list[HotspotVoucher]]:
    if count < 1:
        raise HotspotVoucherError("Count must be at least 1")
    if count > MAX_BATCH_SIZE:
        raise HotspotVoucherError(f"Count cannot exceed {MAX_BATCH_SIZE}")
    if price < 0:
        raise HotspotVoucherError("Price cannot be negative")

    batch_id = uuid.uuid4()
    used: set[str] = set()
    vouchers: list[HotspotVoucher] = []
    for _ in range(count):
        code = await _unique_code(db, prefix, used)
        used.add(code)
        voucher = HotspotVoucher(
            organization_id=organization_id,
            code=code,
            plan_name=plan_name or "Hotspot",
            data_limit_mb=data_limit_mb,
            time_limit_minutes=time_limit_minutes,
            price=price,
            status="unused",
            batch_id=batch_id,
        )
        db.add(voucher)
        vouchers.append(voucher)

    await db.commit()
    for voucher in vouchers:
        await db.refresh(voucher)
    return batch_id, vouchers


def _hotspot_binding_comment(voucher: HotspotVoucher) -> str:
    return f"hotspot:{voucher.code}"


async def _get_hotspot_config(
    db: AsyncSession, organization_id: uuid.UUID
) -> dict:
    result = await db.execute(
        select(OrgSettings).where(OrgSettings.organization_id == organization_id)
    )
    row = result.scalar_one_or_none()
    config = (row.config or {}) if row else {}
    hotspot = config.get("hotspot") or {}
    return hotspot if isinstance(hotspot, dict) else {}


async def _get_router_by_id(
    db: AsyncSession,
    organization_id: uuid.UUID,
    router_id,
    *,
    active_only: bool = True,
) -> Router | None:
    try:
        rid = (
            router_id
            if isinstance(router_id, uuid.UUID)
            else uuid.UUID(str(router_id))
        )
    except (TypeError, ValueError):
        return None

    query = select(Router).where(
        Router.id == rid,
        Router.organization_id == organization_id,
    )
    if active_only:
        query = query.where(Router.is_active == True)  # noqa: E712
    result = await db.execute(query)
    return result.scalar_one_or_none()


async def resolve_hotspot_router(
    db: AsyncSession, organization_id: uuid.UUID
) -> Router | None:
    """Pick the router that serves hotspot access for an organization.

    A router explicitly configured at ``config.hotspot.router_id`` wins (as
    long as it belongs to the organization and is active).  Otherwise the first
    active MikroTik router for the organization is used.
    """
    hotspot = await _get_hotspot_config(db, organization_id)
    router_id = hotspot.get("router_id")
    if router_id:
        return await _get_router_by_id(db, organization_id, router_id)

    result = await db.execute(
        select(Router)
        .where(
            Router.organization_id == organization_id,
            Router.is_active == True,  # noqa: E712
            Router.type.ilike("mikrotik%"),
        )
        .order_by(Router.created_at)
    )
    return result.scalars().first()


def _build_hotspot_backend(router: Router) -> MikroTikBackend:
    return MikroTikBackend(
        host=router.ip_address,
        port=router.api_port,
        username=router.username,
        password=decrypt_secret(router.password_encrypted),
    )


async def authorize_hotspot_device(
    db: AsyncSession,
    voucher: HotspotVoucher,
    mac: str | None,
    ip: str | None = None,
) -> dict:
    """Authorize a device for internet access via a hotspot IP binding.

    Router failures never propagate: activation must still succeed even when
    the router is unreachable.  Returns ``{"authorized": bool, ...}``.
    """
    mac = (mac or "").strip()
    ip_value = (ip or "").strip() or None
    if not mac:
        return {"authorized": False, "reason": "no_mac"}

    router = await resolve_hotspot_router(db, voucher.organization_id)
    if router is None:
        logger.warning(
            "No active hotspot router configured for organization %s",
            voucher.organization_id,
        )
        return {"authorized": False, "reason": "no_hotspot_router"}

    backend = _build_hotspot_backend(router)
    comment = _hotspot_binding_comment(voucher)
    result = await backend.add_hotspot_binding(mac=mac, ip=ip_value, comment=comment)
    if not result.get("success"):
        logger.warning(
            "Failed to add hotspot binding for voucher %s on router %s: %s",
            voucher.code,
            router.id,
            result.get("error"),
        )
        return {
            "authorized": False,
            "reason": result.get("error") or "router_error",
            "router_id": str(router.id),
        }

    try:
        await backend.kick_hotspot_active(mac)
    except Exception:  # pragma: no cover - defensive; kick is best effort
        logger.exception(
            "Failed to kick active hotspot session for voucher %s", voucher.code
        )

    voucher.authorized_mac = mac
    voucher.authorized_ip = ip_value
    voucher.router_id = router.id
    await db.commit()
    await db.refresh(voucher)
    return {
        "authorized": True,
        "router_id": str(router.id),
        "mac": voucher.authorized_mac,
        "ip": voucher.authorized_ip,
        "binding": result,
    }


async def _deauthorize_voucher(
    db: AsyncSession, voucher: HotspotVoucher
) -> None:
    """Best-effort removal of a voucher's bypass binding.

    Never raises and always clears the stored authorization fields so a stale
    binding is not tracked forever.
    """
    mac = (voucher.authorized_mac or "").strip()
    router_id = voucher.router_id
    if mac and router_id:
        try:
            router = await _get_router_by_id(
                db, voucher.organization_id, router_id, active_only=False
            )
            if router is not None:
                backend = _build_hotspot_backend(router)
                result = await backend.remove_hotspot_binding(
                    mac=mac, comment=_hotspot_binding_comment(voucher)
                )
                if not result.get("success"):
                    logger.warning(
                        "Failed to remove hotspot binding for voucher %s: %s",
                        voucher.code,
                        result.get("error"),
                    )
            else:
                logger.warning(
                    "Router %s for voucher %s was not found; clearing authorization",
                    router_id,
                    voucher.code,
                )
        except Exception:  # pragma: no cover - defensive; must never fail
            logger.exception(
                "Failed to remove hotspot binding for voucher %s", voucher.code
            )

    voucher.authorized_mac = None
    voucher.authorized_ip = None
    voucher.router_id = None


async def _expire_if_needed(db: AsyncSession, voucher: HotspotVoucher) -> HotspotVoucher:
    if (
        voucher.status == "active"
        and voucher.expires_at is not None
        and _ensure_aware(voucher.expires_at) <= _utcnow()
    ):
        await _deauthorize_voucher(db, voucher)
        voucher.status = "expired"
        await db.commit()
        await db.refresh(voucher)
    return voucher


async def get_voucher_by_code(
    db: AsyncSession, code: str, organization_id: uuid.UUID | None = None
) -> HotspotVoucher | None:
    query = select(HotspotVoucher).where(HotspotVoucher.code == normalize_code(code))
    if organization_id is not None:
        query = query.where(HotspotVoucher.organization_id == organization_id)
    result = await db.execute(query)
    voucher = result.scalar_one_or_none()
    if voucher is None:
        return None
    return await _expire_if_needed(db, voucher)


async def redeem_voucher(db: AsyncSession, code: str) -> HotspotVoucher:
    voucher = await get_voucher_by_code(db, code)
    if voucher is None:
        raise HotspotVoucherError("Voucher not found", 404)

    if voucher.status == "revoked":
        raise HotspotVoucherError("Voucher has been revoked")
    if voucher.status == "used":
        raise HotspotVoucherError("Voucher has already been used")
    if voucher.status == "expired":
        raise HotspotVoucherError("Voucher has expired")
    if voucher.status == "active":
        return voucher

    now = _utcnow()
    voucher.status = "active"
    voucher.activated_at = now
    if voucher.time_limit_minutes:
        voucher.expires_at = now + timedelta(minutes=voucher.time_limit_minutes)
    await db.commit()
    await db.refresh(voucher)
    return voucher


async def revoke_voucher(db: AsyncSession, voucher: HotspotVoucher) -> HotspotVoucher:
    if voucher.status not in ("unused", "active"):
        raise HotspotVoucherError(f"Cannot revoke a voucher that is {voucher.status}")
    if voucher.status == "active":
        await _deauthorize_voucher(db, voucher)
    voucher.status = "revoked"
    await db.commit()
    await db.refresh(voucher)
    return voucher


async def expire_overdue_vouchers(
    db: AsyncSession, organization_id: uuid.UUID | None = None
) -> int:
    query = select(HotspotVoucher).where(HotspotVoucher.status == "active")
    if organization_id is not None:
        query = query.where(HotspotVoucher.organization_id == organization_id)
    result = await db.execute(query)
    now = _utcnow()
    expired = 0
    for voucher in result.scalars().all():
        if voucher.expires_at is not None and _ensure_aware(voucher.expires_at) <= now:
            await _deauthorize_voucher(db, voucher)
            voucher.status = "expired"
            expired += 1
    if expired:
        await db.commit()
    return expired


async def get_voucher_stats(
    db: AsyncSession, organization_id: uuid.UUID
) -> dict[str, int]:
    await expire_overdue_vouchers(db, organization_id)
    result = await db.execute(
        select(HotspotVoucher.status, func.count(HotspotVoucher.id))
        .where(HotspotVoucher.organization_id == organization_id)
        .group_by(HotspotVoucher.status)
    )
    counts = {status: count for status, count in result.all()}
    stats = {
        "unused": counts.get("unused", 0),
        "active": counts.get("active", 0),
        "used": counts.get("used", 0),
        "expired": counts.get("expired", 0),
        "revoked": counts.get("revoked", 0),
    }
    stats["total"] = sum(stats.values())
    return stats


def transaction_link_value(mpesa_tx: MpesaTransaction) -> str:
    return (
        mpesa_tx.transaction_id
        or mpesa_tx.receipt_number
        or mpesa_tx.checkout_request_id
        or str(mpesa_tx.id)
    )


async def find_voucher_for_transaction(
    db: AsyncSession, mpesa_tx: MpesaTransaction
) -> HotspotVoucher | None:
    link = transaction_link_value(mpesa_tx)
    result = await db.execute(
        select(HotspotVoucher).where(
            HotspotVoucher.organization_id == mpesa_tx.organization_id,
            HotspotVoucher.mpesa_transaction_id == link,
        )
    )
    return result.scalar_one_or_none()


async def issue_voucher_for_transaction(
    db: AsyncSession, mpesa_tx: MpesaTransaction
) -> HotspotVoucher | None:
    """Issue (or return the already-issued) voucher for a completed payment."""
    raw_request = mpesa_tx.raw_request or {}
    if raw_request.get("kind") != "hotspot_purchase":
        return None

    existing = await find_voucher_for_transaction(db, mpesa_tx)
    if existing is not None:
        return existing

    spec = raw_request.get("voucher") or {}
    plan_name = spec.get("plan_name") or "Hotspot"
    price = spec.get("price")
    if price is None:
        price = float(mpesa_tx.amount or 0)

    code = await _unique_code(db, spec.get("prefix"))
    voucher = HotspotVoucher(
        organization_id=mpesa_tx.organization_id,
        code=code,
        plan_name=plan_name,
        data_limit_mb=spec.get("data_limit_mb"),
        time_limit_minutes=spec.get("time_limit_minutes"),
        price=price,
        status="unused",
        batch_id=uuid.uuid4(),
        customer_id=mpesa_tx.customer_id,
        phone=mpesa_tx.phone_number,
        mpesa_transaction_id=transaction_link_value(mpesa_tx),
    )
    db.add(voucher)
    await db.flush()
    logger.info(
        "Issued hotspot voucher %s for M-Pesa transaction %s",
        voucher.code,
        voucher.mpesa_transaction_id,
    )

    recipient = normalize_phone(mpesa_tx.phone_number)
    if recipient:
        try:
            sent, error, _provider = await send_voucher_sms(db, voucher, recipient)
            if error and not sent:
                logger.warning(
                    "Hotspot voucher SMS not sent for %s: %s", voucher.code, error
                )
        except Exception:  # pragma: no cover - defensive; SMS must never block
            logger.exception(
                "Failed to send hotspot voucher SMS for %s", voucher.code
            )

    return voucher
