import uuid
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.customer import Customer
from app.models.invoice import Invoice, InvoiceItem
from app.models.plan import Plan
from app.models.subscription import Subscription
from app.services.sequence_service import next_invoice_number
from app.services.tax import calculate_total_with_vat
from app.services.invoice_service import InvoiceService
from app.logging_config import get_logger

logger = get_logger("billing_engine")


CYCLE_DAYS = {
    "monthly": 30,
    "quarterly": 90,
    "yearly": 365,
    "biannually": 180,
}


def _add_billing_cycle(current: date, cycle: str) -> date:
    mapping = {
        "monthly": relativedelta(months=1),
        "quarterly": relativedelta(months=3),
        "yearly": relativedelta(years=1),
        "biannually": relativedelta(months=6),
    }
    delta = mapping.get(cycle, relativedelta(months=1))
    return current + delta


def _calculate_prorated_price(
    price: float,
    cycle: str,
    start_date: date,
    next_billing_date: date,
) -> float:
    days_in_cycle = CYCLE_DAYS.get(cycle, 30)
    # Days actually used in the current billing period
    days_used = (next_billing_date - start_date).days
    if days_used >= days_in_cycle or days_used <= 0:
        return price
    daily_rate = price / days_in_cycle
    return round(days_used * daily_rate, 2)


async def run_billing(
    db: AsyncSession,
    organization_id: uuid.UUID,
    target_date: date | None = None,
) -> list[Invoice]:
    target = target_date or date.today()

    result = await db.execute(
        select(Subscription).where(
            Subscription.organization_id == organization_id,
            Subscription.status == "active",
            Subscription.next_billing_date <= target,
        )
    )
    subscriptions = result.scalars().all()
    created_invoices: list[Invoice] = []

    for sub in subscriptions:
        plan_result = await db.execute(
            select(Plan).where(Plan.id == sub.plan_id)
        )
        plan = plan_result.scalar_one_or_none()
        if not plan:
            continue

        cust_result = await db.execute(
            select(Customer).where(Customer.id == sub.customer_id)
        )
        customer = cust_result.scalar_one_or_none()
        if not customer:
            continue

        invoice = await _generate_invoice(
            db, organization_id, sub, plan, customer, target
        )
        if invoice:
            sub.next_billing_date = _add_billing_cycle(sub.next_billing_date, plan.billing_cycle)
            created_invoices.append(invoice)

    await db.commit()
    for inv in created_invoices:
        await db.refresh(inv)

    invoice_service = InvoiceService(db)
    emailed_count = 0
    for inv in created_invoices:
        try:
            cust_result = await db.execute(
                select(Customer).where(Customer.id == inv.customer_id)
            )
            customer = cust_result.scalar_one_or_none()
            if customer and customer.email:
                sent = await invoice_service.send_invoice_email(inv.id, organization_id)
                if sent:
                    emailed_count += 1
                    logger.info("Invoice %s emailed to %s", inv.invoice_number, customer.email)
                else:
                    logger.warning("Invoice %s email skipped (no SMTP / no email)", inv.invoice_number)
        except Exception as e:
            logger.error("Failed to email invoice %s: %s", inv.invoice_number, e)

    logger.info("Billing run: %s invoices created, %s emailed", len(created_invoices), emailed_count)
    return created_invoices


async def _generate_invoice(
    db: AsyncSession,
    organization_id: uuid.UUID,
    subscription: Subscription,
    plan: Plan,
    customer: Customer,
    issue_date: date,
) -> Invoice | None:
    due_date = issue_date + timedelta(days=7)
    price = float(plan.price)

    # Fix the proration condition: trigger when subscriber hasn't had a full cycle
    days_since_start = (subscription.next_billing_date - subscription.start_date.date()).days
    cycle_days = CYCLE_DAYS.get(plan.billing_cycle, 30)
    if 0 < days_since_start < cycle_days:
        price = _calculate_prorated_price(
            price, plan.billing_cycle,
            subscription.start_date.date(),
            subscription.next_billing_date,
        )

    invoice_number = await next_invoice_number(db, organization_id)
    # plan.price is VAT-inclusive (total). Back out VAT for accounting.
    if plan.is_taxable:
        vat_amount = round(price * 16 / 116, 2)
        subtotal = round(price - vat_amount, 2)
    else:
        vat_amount = 0.0
        subtotal = price

    invoice = Invoice(
        organization_id=organization_id,
        customer_id=customer.id,
        subscription_id=subscription.id,
        invoice_number=invoice_number,
        issue_date=issue_date,
        due_date=due_date,
        subtotal=subtotal,
        vat_amount=vat_amount,
        total=price,
        balance_due=price,
        status="draft",
    )
    db.add(invoice)
    await db.flush()

    item = InvoiceItem(
        invoice_id=invoice.id,
        description=f"{plan.name} ({plan.download_speed_mbps}/{plan.upload_speed_mbps} Mbps) - {plan.billing_cycle}",
        quantity=1,
        unit_price=subtotal,
        total=subtotal,
        is_taxable=plan.is_taxable,
        tax_rate=16.00 if plan.is_taxable else 0.0,
        tax_amount=vat_amount,
    )
    db.add(item)

    # Add setup fee — only on the first invoice (no prior invoices for this subscription)
    if plan.setup_fee > 0:
        from sqlalchemy import func
        prior = await db.execute(
            select(func.count()).where(
                Invoice.subscription_id == subscription.id,
                Invoice.id != invoice.id,
            )
        )
        if prior.scalar() == 0:
            setup_price = float(plan.setup_fee)
            setup_vat = round(setup_price * 16 / 116, 2) if plan.is_taxable else 0.0
            setup_subtotal = round(setup_price - setup_vat, 2)
            setup_item = InvoiceItem(
                invoice_id=invoice.id,
                description=f"Setup fee - {plan.name}",
                quantity=1,
                unit_price=setup_subtotal,
                total=setup_subtotal,
                is_taxable=plan.is_taxable,
                tax_rate=16.00 if plan.is_taxable else 0.0,
                tax_amount=setup_vat,
            )
            db.add(setup_item)
            invoice.subtotal = float(invoice.subtotal) + setup_subtotal
            invoice.total = float(invoice.total) + setup_price
            invoice.balance_due = float(invoice.balance_due) + setup_price

    return invoice


async def preview_billing(
    db: AsyncSession,
    organization_id: uuid.UUID,
    target_date: date | None = None,
) -> list[dict]:
    target = target_date or date.today()

    result = await db.execute(
        select(Subscription).where(
            Subscription.organization_id == organization_id,
            Subscription.status == "active",
            Subscription.next_billing_date <= target,
        )
    )
    subscriptions = result.scalars().all()
    preview: list[dict] = []

    for sub in subscriptions:
        plan_result = await db.execute(
            select(Plan).where(Plan.id == sub.plan_id)
        )
        plan = plan_result.scalar_one_or_none()
        if not plan:
            continue

        cust_result = await db.execute(
            select(Customer).where(Customer.id == sub.customer_id)
        )
        customer = cust_result.scalar_one_or_none()
        if not customer:
            continue

        price = float(plan.price)
        days_since_start = (sub.next_billing_date - sub.start_date.date()).days
        cycle_days = CYCLE_DAYS.get(plan.billing_cycle, 30)
        if 0 < days_since_start < cycle_days:
            price = _calculate_prorated_price(
                price, plan.billing_cycle,
                sub.start_date.date(),
                sub.next_billing_date,
            )

        # plan.price is VAT-inclusive — back out VAT for display
        if plan.is_taxable:
            vat = round(price * 16 / 116, 2)
            subtotal = round(price - vat, 2)
        else:
            vat = 0.0
            subtotal = price
        preview.append({
            "customer_name": f"{customer.first_name} {customer.last_name}",
            "customer_id": str(customer.id),
            "plan_name": plan.name,
            "price": subtotal,
            "vat": vat,
            "total": price,
            "setup_fee": float(plan.setup_fee) if plan.setup_fee > 0 else 0,
            "next_billing": sub.next_billing_date.isoformat(),
        })

    return preview
