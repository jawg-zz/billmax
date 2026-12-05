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

logger = get_logger("services.hotspot")

# Ambiguous characters (0/O, 1/I) are excluded so codes are easy to read aloud.
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
MAX_BATCH_SIZE = 500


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


async def _expire_if_needed(db: AsyncSession, voucher: HotspotVoucher) -> HotspotVoucher:
    if (
        voucher.status == "active"
        and voucher.expires_at is not None
        and _ensure_aware(voucher.expires_at) <= _utcnow()
    ):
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
    return voucher
