"""Regression tests: invoice creation must validate org ownership."""

import uuid
from datetime import date, timedelta

import pytest
from fastapi import HTTPException

from app.models.customer import Customer
from app.models.organization import Organization
from app.models.plan import Plan
from app.models.subscription import Subscription
from app.schemas.invoice import InvoiceCreate, InvoiceItemCreate
from app.services.invoice_service import InvoiceService


async def _seed_org_customer_subscription(db, name: str):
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
    return org_id, customer_id, subscription_id


def _invoice_data(customer_id, subscription_id=None):
    return InvoiceCreate(
        customer_id=customer_id,
        subscription_id=subscription_id,
        issue_date=date.today(),
        due_date=date.today() + timedelta(days=7),
        items=[InvoiceItemCreate(description="Service", quantity=1, unit_price=1000)],
    )


@pytest.mark.asyncio
async def test_create_invoice_rejects_customer_from_other_org(db_session):
    org_a, _, _ = await _seed_org_customer_subscription(db_session, "ISP A")
    _, customer_b, _ = await _seed_org_customer_subscription(db_session, "ISP B")
    await db_session.commit()

    service = InvoiceService(db_session)
    with pytest.raises(HTTPException) as exc_info:
        await service.create_invoice(_invoice_data(customer_b), org_a)

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_create_invoice_rejects_subscription_from_other_org(db_session):
    org_a, customer_a, _ = await _seed_org_customer_subscription(db_session, "ISP A")
    _, _, subscription_b = await _seed_org_customer_subscription(db_session, "ISP B")
    await db_session.commit()

    service = InvoiceService(db_session)
    with pytest.raises(HTTPException) as exc_info:
        await service.create_invoice(
            _invoice_data(customer_a, subscription_b), org_a
        )

    assert exc_info.value.status_code == 404
