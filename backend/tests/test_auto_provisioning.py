"""Tests for best-effort automatic provisioning and status syncing."""

import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.api.v1.subscriptions import create_subscription, update_subscription
from app.models.audit_log import AuditLog
from app.models.customer import Customer
from app.models.organization import Organization
from app.models.plan import Plan
from app.models.router import Router
from app.models.settings import OrgSettings
from app.models.subscription import Subscription
from app.models.user import User
from app.schemas.subscription import SubscriptionCreate, SubscriptionUpdate
from app.services import auto_provisioning


async def _seed(
    db,
    *,
    auto_provision=False,
    auto_sync=True,
    router_count=0,
):
    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    customer_id = uuid.uuid4()
    plan_id = uuid.uuid4()

    db.add(Organization(id=org_id, name="Auto Prov ISP"))
    db.add(
        User(
            id=user_id,
            email=f"user-{user_id.hex[:8]}@example.com",
            hashed_password="x",
            role="admin",
            is_active=True,
            is_superuser=False,
            is_verified=True,
            organization_id=org_id,
        )
    )
    db.add(
        Customer(
            id=customer_id,
            organization_id=org_id,
            first_name="Jane",
            last_name="Doe",
            phone="0700000000",
        )
    )
    db.add(
        Plan(
            id=plan_id,
            organization_id=org_id,
            name="Fiber 10",
            type="fiber",
            download_speed_mbps=10,
            upload_speed_mbps=10,
            price=1000,
            billing_cycle="monthly",
        )
    )
    db.add(
        OrgSettings(
            organization_id=org_id,
            config={
                "provisioning": {
                    "auto_provision": auto_provision,
                    "auto_sync_status": auto_sync,
                }
            },
        )
    )

    routers = []
    for index in range(router_count):
        router = Router(
            organization_id=org_id,
            name=f"Router {index}",
            ip_address=f"192.0.2.{index + 10}",
            api_port=8728,
            username="admin",
            type="mikrotik_routeros",
            is_active=True,
        )
        db.add(router)
        routers.append(router)

    await db.commit()
    for router in routers:
        await db.refresh(router)

    user = await db.get(User, user_id)
    return {
        "org_id": org_id,
        "user": user,
        "customer_id": customer_id,
        "plan_id": plan_id,
        "routers": routers,
    }


def _create_payload(seeded, router_id=None):
    return SubscriptionCreate(
        customer_id=seeded["customer_id"],
        plan_id=seeded["plan_id"],
        router_id=router_id,
        next_billing_date=date.today() + timedelta(days=30),
    )


async def _add_subscription(db, seeded, *, status="active", router_id=None):
    sub = Subscription(
        organization_id=seeded["org_id"],
        customer_id=seeded["customer_id"],
        plan_id=seeded["plan_id"],
        router_id=router_id,
        status=status,
        next_billing_date=date.today() + timedelta(days=30),
    )
    db.add(sub)
    await db.commit()
    await db.refresh(sub)
    return sub


async def test_create_auto_provisions_when_enabled(db_session, monkeypatch):
    seeded = await _seed(db_session, auto_provision=True, router_count=1)
    router = seeded["routers"][0]
    calls = []

    async def fake_provision(db, subscription_id, organization_id):
        calls.append((subscription_id, organization_id))
        return {"success": True, "username": "ISP-TEST"}

    monkeypatch.setattr(auto_provisioning, "provision_subscription", fake_provision)

    sub = await create_subscription(
        _create_payload(seeded, router_id=router.id), db_session, seeded["user"]
    )

    assert len(calls) == 1
    assert calls[0][0] == sub.id
    assert calls[0][1] == seeded["org_id"]


async def test_create_does_not_provision_when_disabled(db_session, monkeypatch):
    seeded = await _seed(db_session, auto_provision=False, router_count=1)
    router = seeded["routers"][0]
    calls = []

    async def fake_provision(db, subscription_id, organization_id):
        calls.append(subscription_id)
        return {"success": True}

    monkeypatch.setattr(auto_provisioning, "provision_subscription", fake_provision)

    await create_subscription(
        _create_payload(seeded, router_id=router.id), db_session, seeded["user"]
    )

    assert calls == []


async def test_create_without_router_or_fallback_does_not_provision(
    db_session, monkeypatch
):
    seeded = await _seed(db_session, auto_provision=True, router_count=0)
    calls = []

    async def fake_provision(db, subscription_id, organization_id):
        calls.append(subscription_id)
        return {"success": True}

    monkeypatch.setattr(auto_provisioning, "provision_subscription", fake_provision)

    await create_subscription(
        _create_payload(seeded, router_id=None), db_session, seeded["user"]
    )

    assert calls == []


async def test_create_uses_single_active_router_as_fallback(db_session, monkeypatch):
    seeded = await _seed(db_session, auto_provision=True, router_count=1)
    router = seeded["routers"][0]
    calls = []

    async def fake_provision(db, subscription_id, organization_id):
        calls.append(subscription_id)
        return {"success": True}

    monkeypatch.setattr(auto_provisioning, "provision_subscription", fake_provision)

    sub = await create_subscription(
        _create_payload(seeded, router_id=None), db_session, seeded["user"]
    )

    assert len(calls) == 1
    refreshed = (
        await db_session.execute(select(Subscription).where(Subscription.id == sub.id))
    ).scalar_one()
    assert refreshed.router_id == router.id


async def test_provisioning_failure_is_swallowed(db_session, monkeypatch):
    seeded = await _seed(db_session, auto_provision=True, router_count=1)
    router = seeded["routers"][0]

    async def failing_provision(db, subscription_id, organization_id):
        raise RuntimeError("router unreachable")

    monkeypatch.setattr(auto_provisioning, "provision_subscription", failing_provision)

    # The handler must still return normally (the route is declared as 201).
    await create_subscription(
        _create_payload(seeded, router_id=router.id), db_session, seeded["user"]
    )

    stored = (
        await db_session.execute(
            select(Subscription).where(Subscription.customer_id == seeded["customer_id"])
        )
    ).scalar_one()
    assert stored is not None

    audit = (
        await db_session.execute(
            select(AuditLog).where(AuditLog.action == "provision")
        )
    ).scalar_one()
    assert audit.new_values["success"] is False


async def test_update_to_suspended_suspends(db_session, monkeypatch):
    seeded = await _seed(db_session, auto_provision=True, auto_sync=True, router_count=1)
    router = seeded["routers"][0]
    sub = await _add_subscription(
        db_session, seeded, status="active", router_id=router.id
    )
    calls = []

    async def fake_suspend(db, subscription_id, organization_id):
        calls.append((subscription_id, organization_id))
        return {"success": True}

    monkeypatch.setattr(auto_provisioning, "suspend_subscription", fake_suspend)

    updated = await update_subscription(
        sub.id, SubscriptionUpdate(status="suspended"), db_session, seeded["user"]
    )

    assert updated.status == "suspended"
    assert calls == [(sub.id, seeded["org_id"])]


async def test_update_to_active_restores(db_session, monkeypatch):
    seeded = await _seed(db_session, auto_provision=True, auto_sync=True, router_count=1)
    router = seeded["routers"][0]
    sub = await _add_subscription(
        db_session, seeded, status="suspended", router_id=router.id
    )
    calls = []

    async def fake_restore(db, subscription_id, organization_id):
        calls.append((subscription_id, organization_id))
        return {"success": True}

    monkeypatch.setattr(auto_provisioning, "restore_subscription", fake_restore)

    updated = await update_subscription(
        sub.id, SubscriptionUpdate(status="active"), db_session, seeded["user"]
    )

    assert updated.status == "active"
    assert calls == [(sub.id, seeded["org_id"])]


async def test_auto_sync_disabled_does_not_touch_router(db_session, monkeypatch):
    seeded = await _seed(
        db_session, auto_provision=False, auto_sync=False, router_count=1
    )
    router = seeded["routers"][0]
    sub = await _add_subscription(
        db_session, seeded, status="active", router_id=router.id
    )
    calls = []

    async def fake_suspend(db, subscription_id, organization_id):
        calls.append(subscription_id)
        return {"success": True}

    monkeypatch.setattr(auto_provisioning, "suspend_subscription", fake_suspend)

    updated = await update_subscription(
        sub.id, SubscriptionUpdate(status="suspended"), db_session, seeded["user"]
    )

    assert updated.status == "suspended"
    assert calls == []


async def test_auto_provision_writes_audit_log(db_session, monkeypatch):
    seeded = await _seed(db_session, auto_provision=True, router_count=1)
    router = seeded["routers"][0]

    async def fake_provision(db, subscription_id, organization_id):
        return {"success": True, "username": "ISP-AUDIT"}

    monkeypatch.setattr(auto_provisioning, "provision_subscription", fake_provision)

    sub = await create_subscription(
        _create_payload(seeded, router_id=router.id), db_session, seeded["user"]
    )

    audit = (
        await db_session.execute(
            select(AuditLog).where(
                AuditLog.action == "provision",
                AuditLog.resource_type == "subscription",
            )
        )
    ).scalar_one()
    assert audit.resource_id == str(sub.id)
    assert audit.new_values["success"] is True
    assert audit.new_values["router_id"] == str(router.id)
