"""Tests for the global quick-search endpoint."""

import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from app.api.v1.search import global_search
from app.models.cpe_device import CpeDevice
from app.models.customer import Customer
from app.models.invoice import Invoice
from app.models.organization import Organization
from app.models.plan import Plan
from app.models.subscription import Subscription
from app.models.ticket import Ticket
from app.models.user import User

GROUP_KEYS = {
    "customers",
    "invoices",
    "subscriptions",
    "cpe_devices",
    "plans",
    "tickets",
}


def _user(org_id: uuid.UUID, role: str = "admin") -> User:
    return User(
        id=uuid.uuid4(),
        email=f"staff-{uuid.uuid4().hex[:8]}@example.com",
        hashed_password="x",
        role=role,
        is_active=True,
        is_superuser=False,
        is_verified=True,
        organization_id=org_id,
    )


def _seed_org(db, name: str, first_name: str, last_name: str, token: str):
    org_id = uuid.uuid4()
    customer_id = uuid.uuid4()
    plan_id = uuid.uuid4()
    subscription_id = uuid.uuid4()
    invoice_id = uuid.uuid4()
    device_id = uuid.uuid4()
    ticket_id = uuid.uuid4()

    db.add(Organization(id=org_id, name=name))
    db.add(
        Customer(
            id=customer_id,
            organization_id=org_id,
            first_name=first_name,
            last_name=last_name,
            phone=f"07{uuid.uuid4().int % 10**8:08d}",
            email=f"{token}@example.com",
        )
    )
    db.add(
        Plan(
            id=plan_id,
            organization_id=org_id,
            name=f"{token.title()} Home Fiber",
            type="fiber",
            download_speed_mbps=20,
            upload_speed_mbps=10,
            price=2500,
        )
    )
    db.add(
        Subscription(
            id=subscription_id,
            organization_id=org_id,
            customer_id=customer_id,
            plan_id=plan_id,
            status="active",
            next_billing_date=date.today() + timedelta(days=30),
            provisioned_username=f"{token}.user",
        )
    )
    db.add(
        Invoice(
            id=invoice_id,
            organization_id=org_id,
            customer_id=customer_id,
            invoice_number=f"INV-{token.upper()}",
            issue_date=date.today(),
            due_date=date.today() + timedelta(days=7),
            subtotal=2500,
            total=2500,
            balance_due=2500,
            status="sent",
        )
    )
    db.add(
        CpeDevice(
            id=device_id,
            organization_id=org_id,
            customer_id=customer_id,
            serial_number=f"SN-{token.upper()}",
            model=f"{token.title()}Router",
            manufacturer="Acme",
            device_type="router",
            status="assigned",
        )
    )
    db.add(
        Ticket(
            id=ticket_id,
            organization_id=org_id,
            customer_id=customer_id,
            subject=f"{token.title()} cannot connect",
            description="Connection keeps dropping",
            priority="high",
            status="open",
        )
    )
    return {
        "org_id": org_id,
        "customer_id": customer_id,
        "plan_id": plan_id,
        "subscription_id": subscription_id,
        "invoice_id": invoice_id,
        "device_id": device_id,
        "ticket_id": ticket_id,
    }


@pytest.mark.asyncio
async def test_search_matches_across_entity_types(db_session):
    a = _seed_org(db_session, "ISP A", "Jasmine", "Doe", "jasmine")
    b = _seed_org(db_session, "ISP B", "Jasmine", "Cross", "cross")
    await db_session.commit()

    results = await global_search(
        q="jasmine", limit=5, db=db_session, user=_user(a["org_id"])
    )

    assert set(results.model_dump().keys()) == GROUP_KEYS
    assert [item.id for item in results.customers] == [a["customer_id"]]
    assert [item.id for item in results.invoices] == [a["invoice_id"]]
    assert [item.id for item in results.subscriptions] == [a["subscription_id"]]
    assert [item.id for item in results.cpe_devices] == [a["device_id"]]
    assert [item.id for item in results.plans] == [a["plan_id"]]
    assert [item.id for item in results.tickets] == [a["ticket_id"]]

    assert b["customer_id"] not in {item.id for item in results.customers}
    assert b["invoice_id"] not in {item.id for item in results.invoices}


@pytest.mark.asyncio
async def test_search_does_not_leak_cross_organization_data(db_session):
    a = _seed_org(db_session, "ISP A", "Alice", "Doe", "alice")
    b = _seed_org(db_session, "ISP B", "Crosstenant", "Smith", "crosstenant")
    await db_session.commit()

    results = await global_search(
        q="crosstenant", limit=5, db=db_session, user=_user(a["org_id"])
    )
    assert all(not getattr(results, group) for group in GROUP_KEYS)

    other_results = await global_search(
        q="crosstenant", limit=5, db=db_session, user=_user(b["org_id"])
    )
    assert [item.id for item in other_results.customers] == [b["customer_id"]]


@pytest.mark.asyncio
async def test_search_ignores_short_queries(db_session):
    a = _seed_org(db_session, "ISP A", "Alice", "Doe", "alice")
    await db_session.commit()
    user = _user(a["org_id"])

    for query in ("", "a", " x "):
        results = await global_search(q=query, limit=5, db=db_session, user=user)
        assert all(not getattr(results, group) for group in GROUP_KEYS)


@pytest.mark.asyncio
async def test_search_result_grouping_shape(db_session):
    a = _seed_org(db_session, "ISP A", "Alice", "Doe", "alice")
    await db_session.commit()

    results = await global_search(
        q="alice", limit=5, db=db_session, user=_user(a["org_id"])
    )
    payload = results.model_dump()

    assert set(payload.keys()) == GROUP_KEYS
    for group in GROUP_KEYS:
        assert isinstance(payload[group], list)
        for item in payload[group]:
            assert set(item.keys()) == {"type", "id", "title", "subtitle", "path"}
            assert item["title"]
            assert isinstance(item["subtitle"], str)
            assert item["path"].startswith("/")


@pytest.mark.asyncio
async def test_search_caps_each_group_by_limit(db_session):
    a = _seed_org(db_session, "ISP A", "Alice", "Doe", "alice")
    org_id = a["org_id"]
    for index in range(12):
        db_session.add(
            Customer(
                id=uuid.uuid4(),
                organization_id=org_id,
                first_name="Zephyr",
                last_name=f"Customer{index}",
                phone=f"08{index:08d}",
            )
        )
    await db_session.commit()
    user = _user(org_id)

    default_results = await global_search(
        q="zephyr", limit=5, db=db_session, user=user
    )
    assert len(default_results.customers) == 5

    max_results = await global_search(q="zephyr", limit=10, db=db_session, user=user)
    assert len(max_results.customers) == 10
