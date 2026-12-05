"""Regression tests for the overdue-invoice dunning run."""

import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.models.customer import Customer
from app.models.invoice import Invoice
from app.models.organization import Organization
from app.models.plan import Plan
from app.models.subscription import Subscription
from app.services.dunning import process_overdue


async def _seed_overdue_invoice(db_session, days_overdue: int):
    org_id, customer_id, plan_id, subscription_id, invoice_id = (
        uuid.uuid4() for _ in range(5)
    )
    due_date = date.today() - timedelta(days=days_overdue)

    db_session.add(Organization(id=org_id, name="Test ISP"))
    db_session.add(
        Customer(
            id=customer_id,
            organization_id=org_id,
            first_name="Jane",
            last_name="Doe",
            phone="0712345678",
            email="jane@example.com",
        )
    )
    db_session.add(
        Plan(
            id=plan_id,
            organization_id=org_id,
            name="Fiber 20",
            type="fiber",
            download_speed_mbps=20,
            upload_speed_mbps=20,
            price=3500,
            setup_fee=0,
            billing_cycle="monthly",
            is_taxable=True,
        )
    )
    db_session.add(
        Subscription(
            id=subscription_id,
            organization_id=org_id,
            customer_id=customer_id,
            plan_id=plan_id,
            status="active",
            next_billing_date=date.today() + timedelta(days=30),
        )
    )
    db_session.add(
        Invoice(
            id=invoice_id,
            organization_id=org_id,
            customer_id=customer_id,
            subscription_id=subscription_id,
            invoice_number="INV-TEST-1",
            issue_date=due_date,
            due_date=due_date,
            subtotal=3017.24,
            vat_amount=482.76,
            total=3500,
            balance_due=3500,
            status="sent",
        )
    )
    await db_session.commit()
    return org_id, subscription_id


@pytest.mark.asyncio
@pytest.mark.parametrize("days_overdue", [8, 31])
async def test_process_overdue_does_not_crash(db_session, days_overdue):
    org_id, subscription_id = await _seed_overdue_invoice(db_session, days_overdue)

    actions = await process_overdue(db_session, organization_id=org_id)

    assert any(action["action"] == "reminder_sent" for action in actions)


@pytest.mark.asyncio
async def test_process_overdue_suspends_after_thirty_days(db_session):
    org_id, subscription_id = await _seed_overdue_invoice(db_session, 31)

    await process_overdue(db_session, organization_id=org_id)

    subscription = (
        await db_session.execute(
            select(Subscription).where(Subscription.id == subscription_id)
        )
    ).scalar_one()
    assert subscription.status == "suspended"
