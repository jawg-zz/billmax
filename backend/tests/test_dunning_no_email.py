"""Regression test: dunning must still send WhatsApp when email is absent."""

import uuid
from datetime import date, timedelta

import pytest

from app.models.customer import Customer
from app.models.invoice import Invoice
from app.models.organization import Organization
from app.models.plan import Plan
from app.models.subscription import Subscription
from app.services import dunning


async def _seed_overdue_invoice(db_session, email: str | None):
    org_id, customer_id, plan_id, subscription_id, invoice_id = (
        uuid.uuid4() for _ in range(5)
    )
    due_date = date.today() - timedelta(days=8)

    db_session.add(Organization(id=org_id, name="Test ISP"))
    db_session.add(
        Customer(
            id=customer_id,
            organization_id=org_id,
            first_name="Jane",
            last_name="Doe",
            phone="0712345678",
            email=email,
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
            invoice_number="INV-EMAIL-1",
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
    return org_id


@pytest.mark.asyncio
async def test_dunning_sends_whatsapp_without_email(db_session, monkeypatch):
    org_id = await _seed_overdue_invoice(db_session, email=None)
    calls = {"email": 0, "whatsapp": 0}

    async def fake_send_email(*args, **kwargs):
        calls["email"] += 1
        return True

    async def fake_send_whatsapp(*args, **kwargs):
        calls["whatsapp"] += 1
        return True

    monkeypatch.setattr(dunning, "send_email", fake_send_email)
    monkeypatch.setattr(dunning, "send_whatsapp", fake_send_whatsapp)

    actions = await dunning.process_overdue(db_session, organization_id=org_id)

    assert calls == {"email": 0, "whatsapp": 1}
    assert any(action["action"] == "whatsapp_notification" for action in actions)


@pytest.mark.asyncio
async def test_dunning_sends_both_channels_when_email_present(db_session, monkeypatch):
    org_id = await _seed_overdue_invoice(db_session, email="jane@example.com")
    calls = {"email": 0, "whatsapp": 0}

    async def fake_send_email(*args, **kwargs):
        calls["email"] += 1
        return True

    async def fake_send_whatsapp(*args, **kwargs):
        calls["whatsapp"] += 1
        return True

    monkeypatch.setattr(dunning, "send_email", fake_send_email)
    monkeypatch.setattr(dunning, "send_whatsapp", fake_send_whatsapp)

    await dunning.process_overdue(db_session, organization_id=org_id)

    assert calls == {"email": 1, "whatsapp": 1}
