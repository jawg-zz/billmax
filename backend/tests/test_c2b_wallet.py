"""Tests for M-Pesa C2B allocation and customer wallet credits."""

import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models.customer import Customer
from app.models.customer_credit import CustomerCreditTransaction
from app.models.invoice import Invoice
from app.models.mpesa import MpesaTransaction
from app.models.organization import Organization
from app.models.payment import Payment
from app.models.plan import Plan
from app.models.subscription import Subscription
from app.schemas.invoice import InvoiceCreate, InvoiceItemCreate
from app.services.customer_service import CustomerService
from app.services.invoice_service import InvoiceService
from app.services.mpesa_service import (
    handle_c2b_confirmation,
    handle_c2b_validation,
)


def _c2b_body(*, trans_id, msisdn, amount, bill_ref, shortcode="600000"):
    return {
        "TransactionType": "Pay Bill",
        "TransID": trans_id,
        "TransTime": "20261205120000",
        "TransAmount": str(amount),
        "BusinessShortCode": shortcode,
        "BillRefNumber": bill_ref,
        "InvoiceNumber": "",
        "OrgAccountBalance": "100000.00",
        "ThirdPartyTransID": "",
        "MSISDN": msisdn,
        "FirstName": "Jane",
    }


async def _seed_org_customer(db_session, *, phone="0712345678", wallet=0.0):
    org_id, customer_id = uuid.uuid4(), uuid.uuid4()
    db_session.add(Organization(id=org_id, name="Test ISP"))
    db_session.add(
        Customer(
            id=customer_id,
            organization_id=org_id,
            first_name="Jane",
            last_name="Doe",
            phone=phone,
            wallet_balance=wallet,
        )
    )
    await db_session.commit()
    return org_id, customer_id


def _invoice(org_id, customer_id, *, number, total, status="sent", due_days=0, subscription_id=None):
    return Invoice(
        organization_id=org_id,
        customer_id=customer_id,
        subscription_id=subscription_id,
        invoice_number=number,
        issue_date=date.today(),
        due_date=date.today() + timedelta(days=due_days),
        subtotal=total,
        vat_amount=0,
        total=total,
        balance_due=total,
        status=status,
    )


@pytest.mark.asyncio
async def test_c2b_confirmation_matches_invoice_number(db_session):
    org_id, customer_id = await _seed_org_customer(db_session)
    invoice = _invoice(org_id, customer_id, number="INV-C2B-1", total=1000)
    db_session.add(invoice)
    await db_session.commit()

    result = await handle_c2b_confirmation(
        db_session,
        _c2b_body(
            trans_id="C2B-INV-1",
            msisdn="254712345678",
            amount=1000,
            bill_ref="INV-C2B-1",
        ),
    )

    assert result["success"] is True
    assert result["matched"] is True
    assert result["applied_amount"] == 1000.0
    assert result["credited_amount"] == 0.0

    refreshed = (
        await db_session.execute(select(Invoice).where(Invoice.id == invoice.id))
    ).scalar_one()
    assert float(refreshed.balance_due) == 0.0
    assert refreshed.status == "paid"

    payment = (await db_session.execute(select(Payment))).scalars().one()
    assert float(payment.amount) == 1000.0
    assert payment.payment_method == "mpesa"
    assert payment.transaction_code == "C2B-INV-1"

    mpesa_tx = (await db_session.execute(select(MpesaTransaction))).scalars().one()
    assert mpesa_tx.customer_id == customer_id
    assert mpesa_tx.invoice_id == invoice.id
    assert mpesa_tx.status == "completed"


@pytest.mark.asyncio
async def test_c2b_overpayment_is_credited_to_wallet(db_session):
    org_id, customer_id = await _seed_org_customer(db_session)
    invoice = _invoice(org_id, customer_id, number="INV-C2B-2", total=1000)
    db_session.add(invoice)
    await db_session.commit()

    result = await handle_c2b_confirmation(
        db_session,
        _c2b_body(
            trans_id="C2B-OVER-1",
            msisdn="254712345678",
            amount=1500,
            bill_ref="INV-C2B-2",
        ),
    )

    assert result["applied_amount"] == 1000.0
    assert result["credited_amount"] == 500.0

    customer = (
        await db_session.execute(select(Customer).where(Customer.id == customer_id))
    ).scalar_one()
    assert float(customer.wallet_balance) == 500.0

    ledger = (await db_session.execute(select(CustomerCreditTransaction))).scalars().all()
    assert len(ledger) == 1
    assert float(ledger[0].amount) == 500.0
    assert float(ledger[0].balance_after) == 500.0
    assert ledger[0].transaction_type == "credit"


@pytest.mark.asyncio
async def test_c2b_without_invoice_pays_oldest_then_credits_remainder(db_session):
    org_id, customer_id = await _seed_org_customer(db_session)
    older = _invoice(org_id, customer_id, number="INV-OLD", total=400, due_days=-20)
    newer = _invoice(org_id, customer_id, number="INV-NEW", total=600, due_days=-5)
    db_session.add_all([older, newer])
    await db_session.commit()

    result = await handle_c2b_confirmation(
        db_session,
        _c2b_body(
            trans_id="C2B-PHONE-1",
            msisdn="254712345678",
            amount=1100,
            bill_ref="",
        ),
    )

    assert result["matched"] is True
    assert result["applied_amount"] == 1000.0
    assert result["credited_amount"] == 100.0

    refreshed = {
        inv.invoice_number: inv
        for inv in (await db_session.execute(select(Invoice))).scalars().all()
    }
    assert refreshed["INV-OLD"].status == "paid"
    assert refreshed["INV-NEW"].status == "paid"
    assert float(refreshed["INV-OLD"].balance_due) == 0.0
    assert float(refreshed["INV-NEW"].balance_due) == 0.0

    customer = (
        await db_session.execute(select(Customer).where(Customer.id == customer_id))
    ).scalar_one()
    assert float(customer.wallet_balance) == 100.0


@pytest.mark.asyncio
async def test_c2b_account_reference_matches_customer(db_session):
    org_id, customer_id = await _seed_org_customer(db_session)
    invoice = _invoice(org_id, customer_id, number="INV-REF", total=300)
    db_session.add(invoice)
    await db_session.commit()

    account_ref = f"CUST{customer_id.hex[:8].upper()}"
    result = await handle_c2b_confirmation(
        db_session,
        _c2b_body(
            trans_id="C2B-REF-1",
            msisdn="254799999999",
            amount=300,
            bill_ref=account_ref,
        ),
    )

    assert result["matched"] is True
    assert result["applied_amount"] == 300.0
    refreshed = (
        await db_session.execute(select(Invoice).where(Invoice.id == invoice.id))
    ).scalar_one()
    assert refreshed.status == "paid"


@pytest.mark.asyncio
async def test_c2b_validation_accepts_known_customer(db_session):
    org_id, customer_id = await _seed_org_customer(db_session)
    db_session.add(_invoice(org_id, customer_id, number="INV-VALID", total=500))
    await db_session.commit()

    accepted = await handle_c2b_validation(
        db_session,
        _c2b_body(
            trans_id="C2B-VAL-1",
            msisdn="254712345678",
            amount=500,
            bill_ref="INV-VALID",
        ),
    )
    assert accepted["ResultCode"] == 0

    unknown = await handle_c2b_validation(
        db_session,
        _c2b_body(
            trans_id="C2B-VAL-2",
            msisdn="254700000000",
            amount=500,
            bill_ref="NOT-AN-INVOICE",
        ),
    )
    assert unknown["ResultCode"] == 1

    invalid_amount = await handle_c2b_validation(
        db_session,
        _c2b_body(
            trans_id="C2B-VAL-3",
            msisdn="254712345678",
            amount=0,
            bill_ref="INV-VALID",
        ),
    )
    assert invalid_amount["ResultCode"] == 1


@pytest.mark.asyncio
async def test_credit_balance_applied_when_creating_invoice(db_session):
    org_id, customer_id = await _seed_org_customer(db_session, wallet=500)
    service = InvoiceService(db_session)

    invoice = await service.create_invoice(
        InvoiceCreate(
            customer_id=customer_id,
            issue_date=date.today(),
            due_date=date.today() + timedelta(days=7),
            items=[
                InvoiceItemCreate(
                    description="Monthly internet",
                    quantity=1,
                    unit_price=1000,
                    is_taxable=False,
                )
            ],
        ),
        org_id,
    )

    assert float(invoice.total) == 1000.0
    assert float(invoice.balance_due) == 500.0
    assert invoice.status == "partially_paid"

    customer = (
        await db_session.execute(select(Customer).where(Customer.id == customer_id))
    ).scalar_one()
    assert float(customer.wallet_balance) == 0.0

    payment = (await db_session.execute(select(Payment))).scalars().one()
    assert float(payment.amount) == 500.0
    assert payment.payment_method == "credit_balance"

    ledger = (await db_session.execute(select(CustomerCreditTransaction))).scalars().all()
    assert len(ledger) == 1
    assert ledger[0].transaction_type == "debit"
    assert float(ledger[0].amount) == 500.0


@pytest.mark.asyncio
async def test_c2b_reactivates_suspended_subscription(db_session):
    org_id, customer_id = await _seed_org_customer(db_session)
    plan_id, subscription_id = uuid.uuid4(), uuid.uuid4()
    db_session.add(
        Plan(
            id=plan_id,
            organization_id=org_id,
            name="Fiber 10",
            type="fiber",
            download_speed_mbps=10,
            upload_speed_mbps=10,
            price=500,
            billing_cycle="monthly",
        )
    )
    db_session.add(
        Subscription(
            id=subscription_id,
            organization_id=org_id,
            customer_id=customer_id,
            plan_id=plan_id,
            status="suspended",
            start_date=datetime.now(timezone.utc),
            next_billing_date=date.today() + timedelta(days=30),
            provisioned=True,
            provisioned_username="ISP-TEST",
        )
    )
    invoice = _invoice(
        org_id,
        customer_id,
        number="INV-SUSPENDED",
        total=500,
        status="overdue",
        due_days=-10,
        subscription_id=subscription_id,
    )
    db_session.add(invoice)
    await db_session.commit()

    result = await handle_c2b_confirmation(
        db_session,
        _c2b_body(
            trans_id="C2B-SUSPEND-1",
            msisdn="254712345678",
            amount=500,
            bill_ref="INV-SUSPENDED",
        ),
    )

    assert result["success"] is True
    subscription = (
        await db_session.execute(
            select(Subscription).where(Subscription.id == subscription_id)
        )
    ).scalar_one()
    assert subscription.status == "active"


@pytest.mark.asyncio
async def test_customer_service_wallet_balance_and_history(db_session):
    org_id, customer_id = await _seed_org_customer(db_session)
    service = CustomerService(db_session)

    await service.credit_wallet(
        customer_id, org_id, 250, description="Manual top-up", reference_id="TOP-1"
    )
    await service.debit_wallet(
        customer_id, org_id, 100, description="Adjustment", reference_id="ADJ-1"
    )

    assert await service.get_credit_balance(customer_id, org_id) == 150.0

    history = await service.get_credit_history(customer_id, org_id)
    assert len(history) == 2
    by_type = {tx.transaction_type: tx for tx in history}
    assert set(by_type) == {"credit", "debit"}
    assert float(by_type["debit"].balance_after) == 150.0
    assert float(by_type["credit"].amount) == 250.0
