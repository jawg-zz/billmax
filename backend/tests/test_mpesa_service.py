"""Regression tests for M-Pesa status reconciliation and payments."""

import uuid
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select

from app.models.customer import Customer
from app.models.invoice import Invoice
from app.models.mpesa import MpesaTransaction
from app.models.organization import Organization
from app.models.payment import Payment
from app.services.mpesa_service import query_transaction_status, reconcile_pending


class _CompletedDarajaClient:
    async def query_status(self, checkout_request_id: str) -> dict:
        return {
            "ResultCode": "0",
            "ResultDesc": "The service request is processed successfully.",
            "CallbackMetadata": {
                "Item": [{"Name": "MpesaReceiptNumber", "Value": "QK123ABC"}]
            },
        }


async def _seed_pending_transaction(db_session):
    org_id, customer_id, invoice_id, transaction_id = (uuid.uuid4() for _ in range(4))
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
        Invoice(
            id=invoice_id,
            organization_id=org_id,
            customer_id=customer_id,
            invoice_number="INV-MPESA-1",
            issue_date=date.today(),
            due_date=date.today(),
            subtotal=3017.24,
            vat_amount=482.76,
            total=3500,
            balance_due=3500,
            status="sent",
        )
    )
    db_session.add(
        MpesaTransaction(
            id=transaction_id,
            organization_id=org_id,
            type="stk_push",
            phone_number="254712345678",
            amount=3500,
            checkout_request_id="ws_CO_TEST",
            status="pending",
            customer_id=customer_id,
            invoice_id=invoice_id,
            created_at=datetime.now(timezone.utc),
        )
    )
    await db_session.commit()
    return invoice_id


async def _assert_invoice_paid(db_session, invoice_id):
    invoice = (
        await db_session.execute(select(Invoice).where(Invoice.id == invoice_id))
    ).scalar_one()
    payments = (await db_session.execute(select(Payment))).scalars().all()

    assert float(invoice.balance_due) == 0.0
    assert invoice.status == "paid"
    assert len(payments) == 1
    assert float(payments[0].amount) == 3500.0
    assert payments[0].transaction_code == "QK123ABC"


@pytest.mark.asyncio
async def test_status_query_records_payment_when_completed(db_session):
    invoice_id = await _seed_pending_transaction(db_session)

    await query_transaction_status(
        db_session, "ws_CO_TEST", _CompletedDarajaClient()
    )

    await _assert_invoice_paid(db_session, invoice_id)


@pytest.mark.asyncio
async def test_reconciliation_records_payment_when_completed(db_session):
    invoice_id = await _seed_pending_transaction(db_session)

    await reconcile_pending(db_session, _CompletedDarajaClient())

    await _assert_invoice_paid(db_session, invoice_id)
