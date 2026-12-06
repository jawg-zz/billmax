import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import AnyStaff, BillingStaff, get_daraja_client
from app.models.hotspot import HotspotVoucher
from app.models.mpesa import MpesaTransaction
from app.models.organization import Organization
from app.models.settings import OrgSettings
from app.models.user import User
from app.schemas.hotspot import (
    HotspotConnectRequest,
    HotspotPurchaseRequest,
    HotspotRedeemRequest,
    HotspotSendSmsRequest,
    VoucherGenerateRequest,
)
from app.services.hotspot_service import (
    KENYAN_HOTSPOT_PLANS,
    HotspotVoucherError,
    authorize_hotspot_device,
    expire_overdue_vouchers,
    find_voucher_for_transaction,
    generate_voucher_batch,
    get_voucher_by_code,
    get_voucher_stats,
    issue_voucher_for_transaction,
    normalize_phone,
    normalize_plan,
    redeem_voucher,
    revoke_voucher,
    send_voucher_sms,
)
from app.services.mpesa_service import initiate_stk_push

router = APIRouter(prefix="/hotspot", tags=["hotspot"])


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _voucher_dict(voucher: HotspotVoucher) -> dict:
    return {
        "id": str(voucher.id),
        "organization_id": str(voucher.organization_id),
        "code": voucher.code,
        "plan_name": voucher.plan_name,
        "data_limit_mb": voucher.data_limit_mb,
        "time_limit_minutes": voucher.time_limit_minutes,
        "price": float(voucher.price or 0),
        "status": voucher.status,
        "batch_id": str(voucher.batch_id),
        "customer_id": str(voucher.customer_id) if voucher.customer_id else None,
        "phone": voucher.phone,
        "mpesa_transaction_id": voucher.mpesa_transaction_id,
        "authorized_mac": voucher.authorized_mac,
        "authorized_ip": voucher.authorized_ip,
        "router_id": str(voucher.router_id) if voucher.router_id else None,
        "created_at": _iso(voucher.created_at),
        "activated_at": _iso(voucher.activated_at),
        "expires_at": _iso(voucher.expires_at),
        "used_at": _iso(voucher.used_at),
    }


# ---------------------------------------------------------------------------
# Staff endpoints
# ---------------------------------------------------------------------------


@router.post("/vouchers/generate", status_code=201)
async def generate_vouchers(
    data: VoucherGenerateRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(BillingStaff),
):
    try:
        batch_id, vouchers = await generate_voucher_batch(
            db,
            user.organization_id,
            count=data.count,
            price=data.price,
            plan_name=data.plan_name,
            data_limit_mb=data.data_limit_mb,
            time_limit_minutes=data.time_limit_minutes,
            prefix=data.prefix,
        )
    except HotspotVoucherError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    return {
        "batch_id": str(batch_id),
        "count": len(vouchers),
        "vouchers": [_voucher_dict(voucher) for voucher in vouchers],
    }


@router.get("/vouchers")
async def list_vouchers(
    status: str | None = Query(None),
    batch_id: uuid.UUID | None = Query(None),
    search: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(BillingStaff),
):
    await expire_overdue_vouchers(db, user.organization_id)

    filters = [HotspotVoucher.organization_id == user.organization_id]
    if status:
        filters.append(HotspotVoucher.status == status)
    if batch_id:
        filters.append(HotspotVoucher.batch_id == batch_id)
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                HotspotVoucher.code.ilike(pattern),
                HotspotVoucher.plan_name.ilike(pattern),
                HotspotVoucher.phone.ilike(pattern),
            )
        )

    count_result = await db.execute(
        select(func.count(HotspotVoucher.id)).where(*filters)
    )
    total = count_result.scalar() or 0

    result = await db.execute(
        select(HotspotVoucher)
        .where(*filters)
        .order_by(HotspotVoucher.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    vouchers = list(result.scalars().all())
    return {"total": total, "vouchers": [_voucher_dict(v) for v in vouchers]}


@router.get("/vouchers/stats")
async def voucher_stats(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(BillingStaff),
):
    return await get_voucher_stats(db, user.organization_id)


@router.post("/vouchers/{voucher_id}/revoke")
async def revoke_voucher_endpoint(
    voucher_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(BillingStaff),
):
    result = await db.execute(
        select(HotspotVoucher).where(
            HotspotVoucher.id == voucher_id,
            HotspotVoucher.organization_id == user.organization_id,
        )
    )
    voucher = result.scalar_one_or_none()
    if voucher is None:
        raise HTTPException(status_code=404, detail="Voucher not found")
    try:
        voucher = await revoke_voucher(db, voucher)
    except HotspotVoucherError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return _voucher_dict(voucher)


@router.post("/vouchers/{voucher_id}/send-sms")
async def send_voucher_sms_endpoint(
    voucher_id: uuid.UUID,
    data: HotspotSendSmsRequest | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AnyStaff),
):
    result = await db.execute(
        select(HotspotVoucher).where(
            HotspotVoucher.id == voucher_id,
            HotspotVoucher.organization_id == user.organization_id,
        )
    )
    voucher = result.scalar_one_or_none()
    if voucher is None:
        raise HTTPException(status_code=404, detail="Voucher not found")

    recipient = normalize_phone((data.phone if data else None) or voucher.phone)
    if not recipient:
        raise HTTPException(
            status_code=400, detail="No recipient phone number available"
        )

    sent, error, provider = await send_voucher_sms(db, voucher, recipient)
    await db.commit()
    if not sent:
        raise HTTPException(
            status_code=400, detail=error or "SMS could not be sent"
        )

    return {"sent": True, "phone": recipient, "provider": provider}


# ---------------------------------------------------------------------------
# Public endpoints
# ---------------------------------------------------------------------------


@router.get("/plans")
async def public_hotspot_plans(
    organization_id: uuid.UUID | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    org = await _resolve_organization(db, organization_id)
    configured = await _configured_hotspot_plans(db, org.id)
    source = configured if configured else KENYAN_HOTSPOT_PLANS
    return {
        "currency": "KES",
        "organization_id": str(org.id),
        "plans": [normalize_plan(plan) for plan in source],
    }


@router.get("/status")
async def public_voucher_status(
    code: str = Query(..., min_length=1),
    db: AsyncSession = Depends(get_db),
):
    voucher = await get_voucher_by_code(db, code)
    if voucher is None:
        raise HTTPException(status_code=404, detail="Voucher not found")
    return _voucher_dict(voucher)


@router.post("/redeem")
async def public_redeem_voucher(
    data: HotspotRedeemRequest,
    db: AsyncSession = Depends(get_db),
):
    try:
        voucher = await redeem_voucher(db, data.code)
    except HotspotVoucherError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return _voucher_dict(voucher)


@router.post("/connect")
async def public_connect_device(
    data: HotspotConnectRequest,
    db: AsyncSession = Depends(get_db),
):
    """Activate a voucher and authorize the connecting device for internet.

    When the captive portal supplies the client ``mac`` (and optionally
    ``ip``) the device is added to the hotspot router's bypass list so it is
    online immediately, without a second login.  Router problems never block
    activation; the response reports whether the device is actually online.
    """
    try:
        voucher = await redeem_voucher(db, data.code)
    except HotspotVoucherError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    authorization: dict = {"authorized": False, "reason": "no_mac"}
    if data.mac:
        authorization = await authorize_hotspot_device(
            db, voucher, data.mac, data.ip
        )

    authorized = bool(authorization.get("authorized"))
    reason = authorization.get("reason")
    if authorized:
        message = "Connected. This device is now online."
    elif not data.mac:
        message = (
            "Voucher activated. Share your device MAC address to connect "
            "automatically."
        )
    elif reason == "no_hotspot_router":
        message = (
            "Voucher activated, but no hotspot router is configured. "
            "Use the voucher code on the hotspot login page."
        )
    else:
        message = (
            "Voucher activated, but the router could not authorize this device. "
            "Use the voucher code on the hotspot login page."
        )

    return {
        "status": voucher.status,
        "online": authorized,
        "authorized": authorized,
        "code": voucher.code,
        "expires_at": _iso(voucher.expires_at),
        "voucher": _voucher_dict(voucher),
        "message": message,
    }


async def _resolve_organization(
    db: AsyncSession, organization_id: uuid.UUID | None
) -> Organization:
    if organization_id is not None:
        org = await db.get(Organization, organization_id)
        if org is None or not org.is_active:
            raise HTTPException(status_code=404, detail="Organization not found")
        return org

    result = await db.execute(
        select(Organization).where(Organization.is_active == True)  # noqa: E712
    )
    orgs = list(result.scalars().all())
    if not orgs:
        raise HTTPException(status_code=400, detail="No active organization configured")
    if len(orgs) > 1:
        raise HTTPException(
            status_code=400,
            detail="organization_id is required when multiple organizations exist",
        )
    return orgs[0]


async def _configured_hotspot_plans(
    db: AsyncSession, organization_id: uuid.UUID
) -> list[dict]:
    result = await db.execute(
        select(OrgSettings).where(OrgSettings.organization_id == organization_id)
    )
    row = result.scalar_one_or_none()
    config = (row.config or {}) if row else {}
    hotspot = config.get("hotspot") or {}
    plans = hotspot.get("plans")
    if isinstance(plans, list):
        return [p for p in plans if isinstance(p, dict)]
    if hotspot:
        return [hotspot]
    return []


def _plan_matches(plan: dict, plan_id: str | None, plan_name: str | None) -> bool:
    if plan_id and str(plan.get("id") or plan.get("plan_id") or "") == plan_id:
        return True
    if plan_name:
        name = str(plan.get("name") or plan.get("plan_name") or "")
        if name.lower() == plan_name.strip().lower():
            return True
    return False


async def _resolve_purchase_spec(
    db: AsyncSession, org: Organization, data: HotspotPurchaseRequest
) -> dict:
    plans = await _configured_hotspot_plans(db, org.id)
    selected: dict | None = None
    if data.plan_id or data.plan_name:
        for plan in plans:
            if _plan_matches(plan, data.plan_id, data.plan_name):
                selected = plan
                break
        if selected is None and data.price is None:
            raise HTTPException(status_code=404, detail="Hotspot plan not found")
    elif data.price is None:
        if len(plans) == 1:
            selected = plans[0]
        elif len(plans) > 1:
            raise HTTPException(
                status_code=400, detail="plan_id is required when multiple plans exist"
            )

    selected = selected or {}
    price = data.price if data.price is not None else selected.get("price")
    if price is None:
        raise HTTPException(
            status_code=400,
            detail="A voucher price or configured hotspot plan is required",
        )
    try:
        price = float(price)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid voucher price")
    if price <= 0:
        raise HTTPException(status_code=400, detail="Voucher price must be greater than 0")

    data_limit_mb = (
        data.data_limit_mb
        if data.data_limit_mb is not None
        else selected.get("data_limit_mb")
    )
    time_limit_minutes = (
        data.time_limit_minutes
        if data.time_limit_minutes is not None
        else selected.get("time_limit_minutes")
    )

    return {
        "plan_name": (
            data.plan_name
            or selected.get("name")
            or selected.get("plan_name")
            or "Hotspot"
        ),
        "price": price,
        "data_limit_mb": int(data_limit_mb) if data_limit_mb is not None else None,
        "time_limit_minutes": int(time_limit_minutes)
        if time_limit_minutes is not None
        else None,
        "prefix": selected.get("prefix"),
    }


@router.post("/purchase", status_code=201)
async def purchase_voucher(
    data: HotspotPurchaseRequest,
    db: AsyncSession = Depends(get_db),
    client=Depends(get_daraja_client),
):
    org = await _resolve_organization(db, data.organization_id)
    spec = await _resolve_purchase_spec(db, org, data)

    payment_reference = f"HS-{uuid.uuid4().hex[:10].upper()}"
    raw_request = {
        "kind": "hotspot_purchase",
        "payment_reference": payment_reference,
        "organization_id": str(org.id),
        "phone": data.phone,
        "voucher": spec,
    }

    result = await initiate_stk_push(
        db,
        organization_id=org.id,
        invoice_id=None,
        customer_id=None,
        phone=data.phone,
        amount=spec["price"],
        client=client,
        payment_reference=payment_reference,
        raw_request=raw_request,
    )
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))

    return {
        "success": True,
        "status": "pending",
        "checkout_request_id": result.get("checkout_request_id"),
        "payment_reference": payment_reference,
        "amount": spec["price"],
        "plan_name": spec["plan_name"],
        "message": "STK push sent. Enter your M-Pesa PIN to complete the purchase.",
    }


@router.get("/purchase/{checkout_request_id}")
async def purchase_status(
    checkout_request_id: str,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(MpesaTransaction).where(
            MpesaTransaction.checkout_request_id == checkout_request_id
        )
    )
    mpesa_tx = result.scalar_one_or_none()
    if mpesa_tx is None:
        raise HTTPException(status_code=404, detail="Purchase not found")

    voucher = await find_voucher_for_transaction(db, mpesa_tx)
    if mpesa_tx.status == "completed" and voucher is None:
        voucher = await issue_voucher_for_transaction(db, mpesa_tx)
        if voucher is not None:
            await db.commit()
            await db.refresh(voucher)

    return {
        "status": mpesa_tx.status,
        "checkout_request_id": mpesa_tx.checkout_request_id,
        "payment_reference": mpesa_tx.payment_reference,
        "code": voucher.code if voucher else None,
        "voucher": _voucher_dict(voucher) if voucher else None,
    }
