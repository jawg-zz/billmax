"""Regression tests: usage endpoints must stay inside the caller's org."""

import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.api.v1.usage import api_subscription_usage
from app.models.customer import Customer
from app.models.organization import Organization
from app.models.plan import Plan
from app.models.subscription import Subscription
from app.models.usage import UsageRecord
from app.models.user import User


async def _seed_org_subscription(db, name: str):
    org_id, customer_id, plan_id, subscription_id = (uuid.uuid4() for _ in range(4))
    db.add(Organization(id=org_id, name=name))
    db.add(
        Customer(
            id=customer_id,
            organization_id=org_id,
            first_name="Jane",
            last_name="Doe",
            phone=f"07{uuid.uuid4().int % 10**8:08d}",
        )
    )
    db.add(
        Plan(
            id=plan_id,
            organization_id=org_id,
            name=f"{name} Plan",
            type="fiber",
            download_speed_mbps=10,
            upload_speed_mbps=10,
            price=2000,
            setup_fee=0,
            billing_cycle="monthly",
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
        )
    )
    return org_id, subscription_id


@pytest.mark.asyncio
async def test_subscription_usage_rejects_subscription_from_other_org(db_session):
    org_a, _ = await _seed_org_subscription(db_session, "ISP A")
    _, sub_b = await _seed_org_subscription(db_session, "ISP B")
    db_session.add(
        UsageRecord(
            organization_id=(await db_session.get(Subscription, sub_b)).organization_id,
            subscription_id=sub_b,
            download_bytes=1024,
            upload_bytes=512,
            total_bytes=1536,
            period_start=datetime.now(timezone.utc) - timedelta(days=1),
            period_end=datetime.now(timezone.utc),
            source="test",
        )
    )
    await db_session.commit()

    user_a = User(
        id=uuid.uuid4(),
        email="admin-a@example.com",
        hashed_password="x",
        role="admin",
        is_active=True,
        is_superuser=False,
        is_verified=True,
        organization_id=org_a,
    )

    with pytest.raises(HTTPException) as exc_info:
        await api_subscription_usage(
            subscription_id=sub_b, days=30, db=db_session, user=user_a
        )

    assert exc_info.value.status_code == 404
