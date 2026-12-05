"""Integration tests for invoice generation against a real (SQLite) session."""

import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models.customer import Customer
from app.models.invoice import InvoiceItem
from app.models.organization import Organization
from app.models.plan import Plan
from app.models.subscription import Subscription
from app.services.billing_engine import _generate_invoice


@pytest.mark.asyncio
async def test_setup_fee_is_added_to_first_invoice(db_session):
    org_id, customer_id, plan_id, subscription_id = (uuid.uuid4() for _ in range(4))

    db_session.add(Organization(id=org_id, name="Test ISP"))
    db_session.add(
        Customer(
            id=customer_id,
            organization_id=org_id,
            first_name="Jane",
            last_name="Doe",
            phone="0712345678",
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
            setup_fee=1000,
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
            start_date=datetime.now(timezone.utc),
            next_billing_date=date.today() + timedelta(days=30),
        )
    )
    await db_session.commit()

    subscription = (
        await db_session.execute(
            select(Subscription).where(Subscription.id == subscription_id)
        )
    ).scalar_one()
    plan = (await db_session.execute(select(Plan).where(Plan.id == plan_id))).scalar_one()
    customer = (
        await db_session.execute(select(Customer).where(Customer.id == customer_id))
    ).scalar_one()

    invoice = await _generate_invoice(
        db_session, org_id, subscription, plan, customer, date.today()
    )
    await db_session.commit()

    items = (
        await db_session.execute(
            select(InvoiceItem).where(InvoiceItem.invoice_id == invoice.id)
        )
    ).scalars().all()
    descriptions = [item.description for item in items]

    assert any(description.startswith("Setup fee") for description in descriptions)
    # Plan price (3500) + setup fee (1000), both VAT-inclusive.
    assert float(invoice.total) == 4500.0
