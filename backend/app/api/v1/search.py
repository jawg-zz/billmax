from fastapi import APIRouter, Depends, Query
from sqlalchemy import String, cast, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import AnyStaff
from app.models.cpe_device import CpeDevice
from app.models.customer import Customer
from app.models.invoice import Invoice
from app.models.plan import Plan
from app.models.subscription import Subscription
from app.models.ticket import Ticket
from app.models.user import User
from app.schemas.search import SearchResultItem, SearchResults

router = APIRouter(prefix="/search", tags=["search"])


def _pattern(value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    )
    return f"%{escaped}%"


def _item(
    result_type: str,
    entity_id,
    title: str,
    subtitle: str,
    path: str,
) -> SearchResultItem:
    return SearchResultItem(
        type=result_type,
        id=entity_id,
        title=title or "Untitled",
        subtitle=subtitle or "",
        path=path,
    )


def _customer_name(customer: Customer) -> str:
    return f"{customer.first_name} {customer.last_name}".strip()


def _empty_results() -> SearchResults:
    return SearchResults(
        customers=[],
        invoices=[],
        subscriptions=[],
        cpe_devices=[],
        plans=[],
        tickets=[],
    )


@router.get("", response_model=SearchResults)
async def global_search(
    q: str = Query("", description="Text to search for"),
    limit: int = Query(5, ge=1, le=10, description="Maximum results per group"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(AnyStaff),
):
    text = q.strip()
    if len(text) < 2 or user.organization_id is None:
        return _empty_results()

    pattern = _pattern(text)
    org_id = user.organization_id
    customers: list[SearchResultItem] = []
    invoices: list[SearchResultItem] = []
    subscriptions: list[SearchResultItem] = []
    cpe_devices: list[SearchResultItem] = []
    plans: list[SearchResultItem] = []
    tickets: list[SearchResultItem] = []

    customer_result = await db.execute(
        select(Customer)
        .where(
            Customer.organization_id == org_id,
            or_(
                Customer.first_name.ilike(pattern, escape="\\"),
                Customer.last_name.ilike(pattern, escape="\\"),
                Customer.phone.ilike(pattern, escape="\\"),
                Customer.alternative_phone.ilike(pattern, escape="\\"),
                Customer.id_number.ilike(pattern, escape="\\"),
                Customer.email.ilike(pattern, escape="\\"),
            ),
        )
        .order_by(Customer.first_name, Customer.last_name)
        .limit(limit)
    )
    for customer in customer_result.scalars().all():
        details = customer.phone or ""
        if customer.email:
            details = f"{details} · {customer.email}" if details else customer.email
        customers.append(
            _item(
                "customer",
                customer.id,
                _customer_name(customer),
                details,
                f"/customers/{customer.id}",
            )
        )

    invoice_result = await db.execute(
        select(Invoice, Customer)
        .join(Customer, Invoice.customer_id == Customer.id)
        .where(
            Invoice.organization_id == org_id,
            or_(
                Invoice.invoice_number.ilike(pattern, escape="\\"),
                Customer.first_name.ilike(pattern, escape="\\"),
                Customer.last_name.ilike(pattern, escape="\\"),
                (Customer.first_name + " " + Customer.last_name).ilike(
                    pattern, escape="\\"
                ),
            ),
        )
        .order_by(Invoice.created_at.desc())
        .limit(limit)
    )
    for invoice, customer in invoice_result.all():
        invoices.append(
            _item(
                "invoice",
                invoice.id,
                invoice.invoice_number,
                f"{_customer_name(customer)} · {invoice.status}",
                f"/invoices/{invoice.id}",
            )
        )

    subscription_result = await db.execute(
        select(Subscription, Customer)
        .join(Customer, Subscription.customer_id == Customer.id)
        .where(
            Subscription.organization_id == org_id,
            or_(
                Subscription.provisioned_username.ilike(pattern, escape="\\"),
                Customer.first_name.ilike(pattern, escape="\\"),
                Customer.last_name.ilike(pattern, escape="\\"),
                (Customer.first_name + " " + Customer.last_name).ilike(
                    pattern, escape="\\"
                ),
            ),
        )
        .order_by(Subscription.created_at.desc())
        .limit(limit)
    )
    for subscription, customer in subscription_result.all():
        customer_name = _customer_name(customer)
        title = subscription.provisioned_username or customer_name
        subscriptions.append(
            _item(
                "subscription",
                subscription.id,
                title,
                f"{customer_name} · {subscription.status}",
                f"/subscriptions/{subscription.id}",
            )
        )

    device_result = await db.execute(
        select(CpeDevice)
        .where(
            CpeDevice.organization_id == org_id,
            or_(
                CpeDevice.serial_number.ilike(pattern, escape="\\"),
                CpeDevice.model.ilike(pattern, escape="\\"),
                CpeDevice.manufacturer.ilike(pattern, escape="\\"),
            ),
        )
        .order_by(CpeDevice.serial_number)
        .limit(limit)
    )
    for device in device_result.scalars().all():
        cpe_devices.append(
            _item(
                "cpe_device",
                device.id,
                device.serial_number,
                f"{device.manufacturer} {device.model} · {device.status}",
                "/inventory",
            )
        )

    plan_result = await db.execute(
        select(Plan)
        .where(
            Plan.organization_id == org_id,
            Plan.name.ilike(pattern, escape="\\"),
        )
        .order_by(Plan.name)
        .limit(limit)
    )
    for plan in plan_result.scalars().all():
        plans.append(
            _item(
                "plan",
                plan.id,
                plan.name,
                f"{plan.type.replace('_', ' ').title()} · "
                f"{plan.download_speed_mbps}/{plan.upload_speed_mbps} Mbps",
                "/plans",
            )
        )

    ticket_result = await db.execute(
        select(Ticket)
        .where(
            Ticket.organization_id == org_id,
            or_(
                Ticket.subject.ilike(pattern, escape="\\"),
                cast(Ticket.id, String).ilike(pattern, escape="\\"),
            ),
        )
        .order_by(Ticket.created_at.desc())
        .limit(limit)
    )
    for ticket in ticket_result.scalars().all():
        ticket_number = f"TKT-{str(ticket.id)[:8].upper()}"
        tickets.append(
            _item(
                "ticket",
                ticket.id,
                ticket.subject,
                f"{ticket_number} · {ticket.status}",
                f"/tickets/{ticket.id}",
            )
        )

    return SearchResults(
        customers=customers,
        invoices=invoices,
        subscriptions=subscriptions,
        cpe_devices=cpe_devices,
        plans=plans,
        tickets=tickets,
    )
