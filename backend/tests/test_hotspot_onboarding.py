"""Tests for hotspot onboarding: public plans, voucher SMS and staff resend."""

import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.api.v1.hotspot import public_hotspot_plans, send_voucher_sms_endpoint
from app.models.hotspot import HotspotVoucher
from app.models.mpesa import MpesaTransaction
from app.models.notification import Notification
from app.models.organization import Organization
from app.models.settings import OrgSettings
from app.schemas.hotspot import HotspotSendSmsRequest
from app.services import hotspot_service
from app.services.hotspot_service import (
    issue_voucher_for_transaction,
    normalize_phone,
)


def _staff(org_id):
    return SimpleNamespace(id=uuid.uuid4(), organization_id=org_id, role="admin")


async def _seed_org(db_session, name="Hotspot ISP"):
    org_id = uuid.uuid4()
    db_session.add(Organization(id=org_id, name=name))
    await db_session.commit()
    return org_id


async def _seed_settings(db_session, org_id, config):
    db_session.add(OrgSettings(organization_id=org_id, config=config))
    await db_session.commit()


async def _seed_voucher(db_session, org_id, phone="0712345678"):
    batch_id, vouchers = await hotspot_service.generate_voucher_batch(
        db_session,
        org_id,
        count=1,
        price=100,
        plan_name="1 Day",
        time_limit_minutes=1440,
    )
    voucher = vouchers[0]
    if phone is not None:
        voucher.phone = phone
        await db_session.commit()
        await db_session.refresh(voucher)
    return voucher


async def _seed_completed_transaction(db_session, org_id, phone="0712345678"):
    tx = MpesaTransaction(
        organization_id=org_id,
        type="stk_push",
        phone_number=phone,
        amount=100,
        status="completed",
        checkout_request_id=f"ws_CO_{uuid.uuid4().hex[:8]}",
        raw_request={
            "kind": "hotspot_purchase",
            "voucher": {
                "plan_name": "1 Day",
                "price": 100,
                "data_limit_mb": 1024,
                "time_limit_minutes": 1440,
            },
        },
    )
    db_session.add(tx)
    await db_session.commit()
    await db_session.refresh(tx)
    return tx


# ---------------------------------------------------------------------------
# Public plans
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_plans_fallback_to_kenyan_defaults(db_session):
    org_id = await _seed_org(db_session)

    response = await public_hotspot_plans(None, db_session)

    assert response["currency"] == "KES"
    assert response["organization_id"] == str(org_id)
    plans = response["plans"]
    assert [p["id"] for p in plans] == ["1h", "3h", "1d", "7d"]
    assert [p["price"] for p in plans] == [20.0, 50.0, 100.0, 300.0]
    assert [p["time_limit_minutes"] for p in plans] == [60, 180, 1440, 10080]
    assert all(p["data_limit_mb"] is None for p in plans)


@pytest.mark.asyncio
async def test_plans_return_configured_plans(db_session):
    org_id = await _seed_org(db_session)
    await _seed_settings(
        db_session,
        org_id,
        {
            "hotspot": {
                "plans": [
                    {
                        "name": "Daily Blast",
                        "price": 150,
                        "data_limit_mb": 2048,
                        "time_limit_minutes": 1440,
                        "prefix": "DAY",
                        "description": "Fast daily bundle",
                    },
                    {
                        "id": "custom-week",
                        "name": "Weekly",
                        "price": "300",
                        "time_limit_minutes": 10080,
                    },
                ]
            }
        },
    )

    response = await public_hotspot_plans(org_id, db_session)

    assert response["currency"] == "KES"
    assert response["organization_id"] == str(org_id)
    plans = response["plans"]
    assert len(plans) == 2

    first = plans[0]
    assert first["id"] == "daily-blast"
    assert first["name"] == "Daily Blast"
    assert first["description"] == "Fast daily bundle"
    assert first["price"] == 150.0
    assert first["data_limit_mb"] == 2048
    assert first["time_limit_minutes"] == 1440
    assert first["prefix"] == "DAY"

    assert plans[1]["id"] == "custom-week"
    assert plans[1]["price"] == 300.0
    assert plans[1]["prefix"] is None


# ---------------------------------------------------------------------------
# Phone normalization
# ---------------------------------------------------------------------------


def test_normalize_phone_variants():
    assert normalize_phone("0712345678") == "254712345678"
    assert normalize_phone("+254712345678") == "254712345678"
    assert normalize_phone("254712345678") == "254712345678"
    assert normalize_phone("0712 345 678") == "254712345678"
    assert normalize_phone("") == ""


# ---------------------------------------------------------------------------
# SMS on voucher issuance
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sms_sent_on_issuance(db_session, monkeypatch):
    org_id = await _seed_org(db_session)
    tx = await _seed_completed_transaction(db_session, org_id, phone="0712345678")

    calls = []

    async def fake_config(db, organization_id):
        return {"enabled": True, "provider": "generic_http"}

    async def fake_send(config, phone, message):
        calls.append({"phone": phone, "message": message})
        return True, None

    monkeypatch.setattr(hotspot_service, "get_sms_config", fake_config)
    monkeypatch.setattr(hotspot_service, "send_sms_via_config", fake_send)

    voucher = await issue_voucher_for_transaction(db_session, tx)
    await db_session.commit()

    assert voucher is not None
    assert len(calls) == 1
    assert calls[0]["phone"] == "254712345678"
    assert voucher.code in calls[0]["message"]
    assert "1 Day" in calls[0]["message"]
    assert "Valid 1 day." in calls[0]["message"]

    notifications = (
        await db_session.execute(
            select(Notification).where(Notification.channel == "sms")
        )
    ).scalars().all()
    assert len(notifications) == 1
    assert notifications[0].status == "sent"
    assert notifications[0].recipient == "254712345678"


@pytest.mark.asyncio
async def test_sms_failure_does_not_block_voucher(db_session, monkeypatch):
    org_id = await _seed_org(db_session)
    tx = await _seed_completed_transaction(db_session, org_id)

    async def fake_config(db, organization_id):
        return {"enabled": True, "provider": "generic_http"}

    async def fake_send(config, phone, message):
        return False, "gateway exploded"

    monkeypatch.setattr(hotspot_service, "get_sms_config", fake_config)
    monkeypatch.setattr(hotspot_service, "send_sms_via_config", fake_send)

    voucher = await issue_voucher_for_transaction(db_session, tx)
    await db_session.commit()

    assert voucher is not None
    stored = (
        await db_session.execute(
            select(HotspotVoucher).where(HotspotVoucher.id == voucher.id)
        )
    ).scalar_one()
    assert stored.code == voucher.code

    notifications = (
        await db_session.execute(
            select(Notification).where(Notification.channel == "sms")
        )
    ).scalars().all()
    assert len(notifications) == 1
    assert notifications[0].status == "failed"


@pytest.mark.asyncio
async def test_sms_skipped_when_not_configured(db_session, monkeypatch):
    org_id = await _seed_org(db_session)
    tx = await _seed_completed_transaction(db_session, org_id)

    sent = []

    async def fake_send(config, phone, message):
        sent.append(phone)
        return True, None

    monkeypatch.setattr(hotspot_service, "send_sms_via_config", fake_send)

    voucher = await issue_voucher_for_transaction(db_session, tx)
    await db_session.commit()

    assert voucher is not None
    assert sent == []
    notifications = (
        await db_session.execute(select(Notification))
    ).scalars().all()
    assert notifications == []


# ---------------------------------------------------------------------------
# Staff resend endpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_resend_sms_success_with_override(db_session, monkeypatch):
    org_id = await _seed_org(db_session)
    await _seed_settings(
        db_session,
        org_id,
        {"sms": {"enabled": True, "provider": "generic_http"}},
    )
    voucher = await _seed_voucher(db_session, org_id, phone="0700000000")
    staff = _staff(org_id)

    calls = []

    async def fake_send(config, phone, message):
        calls.append({"phone": phone, "message": message})
        return True, None

    monkeypatch.setattr(hotspot_service, "send_sms_via_config", fake_send)

    response = await send_voucher_sms_endpoint(
        voucher.id,
        HotspotSendSmsRequest(phone="0712345678"),
        db_session,
        staff,
    )

    assert response == {
        "sent": True,
        "phone": "254712345678",
        "provider": "generic_http",
    }
    assert len(calls) == 1
    assert calls[0]["phone"] == "254712345678"
    assert voucher.code in calls[0]["message"]

    notifications = (
        await db_session.execute(
            select(Notification).where(Notification.channel == "sms")
        )
    ).scalars().all()
    assert len(notifications) == 1
    assert notifications[0].status == "sent"


@pytest.mark.asyncio
async def test_resend_sms_fails_when_not_configured(db_session):
    org_id = await _seed_org(db_session)
    voucher = await _seed_voucher(db_session, org_id)
    staff = _staff(org_id)

    with pytest.raises(HTTPException) as exc_info:
        await send_voucher_sms_endpoint(
            voucher.id, HotspotSendSmsRequest(), db_session, staff
        )

    assert exc_info.value.status_code == 400
    assert "not configured" in exc_info.value.detail.lower()


@pytest.mark.asyncio
async def test_resend_sms_unknown_voucher_returns_404(db_session):
    org_id = await _seed_org(db_session)
    staff = _staff(org_id)

    with pytest.raises(HTTPException) as exc_info:
        await send_voucher_sms_endpoint(
            uuid.uuid4(), HotspotSendSmsRequest(), db_session, staff
        )

    assert exc_info.value.status_code == 404
