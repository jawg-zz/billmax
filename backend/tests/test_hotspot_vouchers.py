"""Tests for prepaid hotspot / Wi-Fi vouchers."""

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.api.v1.hotspot import (
    generate_vouchers,
    list_vouchers,
    public_redeem_voucher,
    public_voucher_status,
    purchase_status,
    purchase_voucher,
    revoke_voucher_endpoint,
    voucher_stats,
)
from app.models.hotspot import HotspotVoucher
from app.models.mpesa import MpesaTransaction
from app.models.organization import Organization
from app.schemas.hotspot import (
    HotspotPurchaseRequest,
    HotspotRedeemRequest,
    VoucherGenerateRequest,
)
from app.services.mpesa_service import handle_stk_callback


def _staff(org_id):
    return SimpleNamespace(id=uuid.uuid4(), organization_id=org_id, role="admin")


async def _seed_org(db_session, name="Hotspot ISP"):
    org_id = uuid.uuid4()
    db_session.add(Organization(id=org_id, name=name))
    await db_session.commit()
    return org_id


class _FakeDarajaClient:
    def __init__(self, checkout_request_id="ws_CO_HOTSPOT_1"):
        self.checkout_request_id = checkout_request_id
        self.calls = []

    async def stk_push(self, **kwargs):
        self.calls.append(kwargs)
        return {
            "ResponseCode": "0",
            "ResponseDescription": "Success. Request accepted for processing",
            "MerchantRequestID": "MRQ-HOTSPOT-1",
            "CheckoutRequestID": self.checkout_request_id,
        }


def _stk_callback(checkout_request_id, receipt="QK123ABC"):
    return {
        "Body": {
            "stkCallback": {
                "CheckoutRequestID": checkout_request_id,
                "ResultCode": 0,
                "ResultDesc": "The service request is processed successfully.",
                "CallbackMetadata": {
                    "Item": [{"Name": "MpesaReceiptNumber", "Value": receipt}]
                },
            }
        }
    }


@pytest.mark.asyncio
async def test_generate_batch_creates_unique_codes(db_session):
    org_id = await _seed_org(db_session)
    staff = _staff(org_id)

    response = await generate_vouchers(
        VoucherGenerateRequest(
            count=5,
            price=50,
            plan_name="Daily 500MB",
            data_limit_mb=500,
            time_limit_minutes=1440,
            prefix="WIFI",
        ),
        db_session,
        staff,
    )

    assert response["count"] == 5
    vouchers = response["vouchers"]
    codes = {v["code"] for v in vouchers}
    assert len(codes) == 5
    assert all(code.startswith("WIFI-") for code in codes)
    assert len(vouchers[0]["batch_id"]) > 0
    assert {v["batch_id"] for v in vouchers} == {response["batch_id"]}
    assert vouchers[0]["status"] == "unused"
    assert vouchers[0]["price"] == 50.0

    listing = await list_vouchers(
        status="unused", batch_id=None, search="WIFI", skip=0, limit=100,
        db=db_session, user=staff,
    )
    assert listing["total"] == 5


@pytest.mark.asyncio
async def test_redeem_unused_voucher_activates_with_expiry(db_session):
    org_id = await _seed_org(db_session)
    staff = _staff(org_id)
    response = await generate_vouchers(
        VoucherGenerateRequest(
            count=1, price=20, plan_name="Hourly", time_limit_minutes=60
        ),
        db_session,
        staff,
    )
    code = response["vouchers"][0]["code"]

    redeemed = await public_redeem_voucher(
        HotspotRedeemRequest(code=code.lower()), db_session
    )

    assert redeemed["status"] == "active"
    assert redeemed["activated_at"] is not None
    assert redeemed["expires_at"] is not None

    # A second redemption is idempotent while the voucher is still valid.
    again = await public_redeem_voucher(HotspotRedeemRequest(code=code), db_session)
    assert again["status"] == "active"


@pytest.mark.asyncio
async def test_expired_voucher_cannot_be_redeemed(db_session):
    org_id = await _seed_org(db_session)
    staff = _staff(org_id)
    response = await generate_vouchers(
        VoucherGenerateRequest(count=1, price=10), db_session, staff
    )

    voucher = (
        await db_session.execute(
            select(HotspotVoucher).where(
                HotspotVoucher.code == response["vouchers"][0]["code"]
            )
        )
    ).scalar_one()
    voucher.status = "active"
    voucher.activated_at = datetime.now(timezone.utc) - timedelta(hours=2)
    voucher.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    await db_session.commit()

    status = await public_voucher_status(voucher.code, db_session)
    assert status["status"] == "expired"

    with pytest.raises(HTTPException) as exc_info:
        await public_redeem_voucher(
            HotspotRedeemRequest(code=voucher.code), db_session
        )
    assert exc_info.value.status_code == 400
    assert "expired" in exc_info.value.detail.lower()


@pytest.mark.asyncio
async def test_revoke_voucher_blocks_redemption_and_updates_stats(db_session):
    org_id = await _seed_org(db_session)
    staff = _staff(org_id)
    response = await generate_vouchers(
        VoucherGenerateRequest(count=2, price=30), db_session, staff
    )
    target = response["vouchers"][0]

    revoked = await revoke_voucher_endpoint(
        uuid.UUID(target["id"]), db_session, staff
    )
    assert revoked["status"] == "revoked"

    with pytest.raises(HTTPException) as exc_info:
        await public_redeem_voucher(
            HotspotRedeemRequest(code=target["code"]), db_session
        )
    assert exc_info.value.status_code == 400

    stats = await voucher_stats(db_session, staff)
    assert stats["revoked"] == 1
    assert stats["unused"] == 1
    assert stats["total"] == 2


@pytest.mark.asyncio
async def test_public_status_returns_voucher_details(db_session):
    org_id = await _seed_org(db_session)
    staff = _staff(org_id)
    response = await generate_vouchers(
        VoucherGenerateRequest(
            count=1, price=100, plan_name="Day Pass", data_limit_mb=1024
        ),
        db_session,
        staff,
    )
    code = response["vouchers"][0]["code"]

    status = await public_voucher_status(code, db_session)
    assert status["code"] == code
    assert status["status"] == "unused"
    assert status["plan_name"] == "Day Pass"
    assert status["data_limit_mb"] == 1024

    with pytest.raises(HTTPException) as exc_info:
        await public_voucher_status("NOT-A-CODE", db_session)
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_purchase_issues_voucher_after_stk_callback(db_session):
    org_id = await _seed_org(db_session)
    client = _FakeDarajaClient()

    purchase = await purchase_voucher(
        HotspotPurchaseRequest(
            phone="0712345678",
            organization_id=org_id,
            plan_name="Buy 1GB",
            price=100,
            data_limit_mb=1024,
            time_limit_minutes=1440,
        ),
        db_session,
        client,
    )

    assert purchase["success"] is True
    checkout_id = purchase["checkout_request_id"]
    assert checkout_id == client.checkout_request_id
    assert client.calls[0]["amount"] == 100.0

    tx = (
        await db_session.execute(
            select(MpesaTransaction).where(
                MpesaTransaction.checkout_request_id == checkout_id
            )
        )
    ).scalar_one()
    assert tx.payment_reference == purchase["payment_reference"]
    assert tx.raw_request["kind"] == "hotspot_purchase"
    assert tx.status == "pending"

    pending = await purchase_status(checkout_id, db_session)
    assert pending["status"] == "pending"
    assert pending["code"] is None

    callback = await handle_stk_callback(db_session, _stk_callback(checkout_id))
    assert callback["success"] is True

    completed = await purchase_status(checkout_id, db_session)
    assert completed["status"] == "completed"
    assert completed["code"]
    voucher = await public_voucher_status(completed["code"], db_session)
    assert voucher["status"] == "unused"
    assert voucher["plan_name"] == "Buy 1GB"
    assert voucher["data_limit_mb"] == 1024
    assert voucher["mpesa_transaction_id"] == "QK123ABC"

    # Re-delivered callbacks must not issue a second voucher.
    await handle_stk_callback(db_session, _stk_callback(checkout_id))
    all_vouchers = (
        await db_session.execute(
            select(HotspotVoucher).where(HotspotVoucher.organization_id == org_id)
        )
    ).scalars().all()
    assert len(all_vouchers) == 1
