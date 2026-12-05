import uuid
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.customer import Customer
from app.models.invoice import Invoice, InvoiceItem
from app.models.notification import Notification
from app.models.organization import Organization
from app.models.subscription import Subscription
from app.provisioning.registry import get_all_backends
from app.services.email_service import send_email
from app.services.pdf_service import render_email_template
from app.services.sms_service import get_sms_config, send_sms
from app.services.whatsapp_service import send_whatsapp

OVERDUE_DAYS_SUSPEND = 30


async def process_overdue(
    db: AsyncSession,
    organization_id: uuid.UUID | None = None,
) -> list[dict]:
    today = date.today()
    query = select(Invoice).where(
        Invoice.status.in_(["sent", "overdue", "partially_paid"]),
        Invoice.due_date < today,
    )
    if organization_id:
        query = query.where(Invoice.organization_id == organization_id)

    result = await db.execute(query)
    invoices = result.scalars().all()
    actions: list[dict] = []

    for invoice in invoices:
        days_overdue = (today - invoice.due_date).days
        new_status = "overdue" if invoice.status != "overdue" else invoice.status
        invoice.status = new_status

        org_result = await db.execute(
            select(Organization).where(Organization.id == invoice.organization_id)
        )
        org = org_result.scalar_one_or_none()
        if not org:
            continue

        cust_result = await db.execute(
            select(Customer).where(Customer.id == invoice.customer_id)
        )
        customer = cust_result.scalar_one_or_none()
        if not customer:
            continue

        should_suspend = days_overdue >= OVERDUE_DAYS_SUSPEND

        if days_overdue < 7:
            continue

        if days_overdue >= 7 and days_overdue < 14:
            template_name = "dunning_7d.html"
            subject_prefix = "Gentle Reminder"
            whatsapp_text = (
                f"Dear {customer.first_name}, your invoice {invoice.invoice_number} for "
                f"KES {float(invoice.total):,.2f} is {days_overdue} days overdue. "
                f"Please pay at your earliest convenience. - {org.name}"
            )
        elif days_overdue >= 14 and days_overdue < 21:
            template_name = "dunning_14d.html"
            subject_prefix = "Firm Reminder"
            whatsapp_text = (
                f"Dear {customer.first_name}, your invoice {invoice.invoice_number} for "
                f"KES {float(invoice.total):,.2f} is {days_overdue} days overdue. "
                f"Please pay immediately to avoid late fees. - {org.name}"
            )
        elif days_overdue >= 21:
            template_name = "dunning_21d.html"
            subject_prefix = "Final Notice"
            whatsapp_text = (
                f"Dear {customer.first_name}, FINAL NOTICE: Your invoice "
                f"{invoice.invoice_number} for KES {float(invoice.total):,.2f} is "
                f"{days_overdue} days overdue. Service will be suspended if not paid. "
                f"- {org.name}"
            )

        # Email is optional — customers without an address still receive WhatsApp.
        if customer.email:
            html_body = render_email_template(
                template_name,
                customer_name=f"{customer.first_name} {customer.last_name}",
                invoice_number=invoice.invoice_number,
                total=float(invoice.total),
                due_date=invoice.due_date.isoformat(),
                days_overdue=days_overdue,
                org_name=org.name,
            )

            sent = await send_email(
                to=customer.email,
                subject=f"{subject_prefix}: Invoice {invoice.invoice_number} from {org.name}",
                html_body=html_body,
            )

            notification = Notification(
                organization_id=invoice.organization_id,
                customer_id=customer.id,
                recipient=customer.email,
                subject=f"{subject_prefix} - Invoice {invoice.invoice_number}",
                body=html_body,
                channel="email",
                status="sent" if sent else "failed",
                sent_at=datetime.now(timezone.utc) if sent else None,
            )
            db.add(notification)

        # Deduplicate WhatsApp notifications — one per invoice per day.
        start_of_day = datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc)
        existing_notif = await db.execute(
            select(Notification).where(
                Notification.customer_id == customer.id,
                Notification.channel == "whatsapp",
                Notification.created_at >= start_of_day,
                Notification.body.contains(invoice.invoice_number),
            )
        )
        whatsapp_sent = False
        if customer.phone and not existing_notif.scalar_one_or_none():
            whatsapp_sent = await send_whatsapp(
                db,
                organization_id=invoice.organization_id,
                customer_id=customer.id,
                recipient=customer.phone,
                message=whatsapp_text,
            )
            actions.append({
                "action": "whatsapp_notification",
                "customer_id": str(customer.id),
                "invoice_id": str(invoice.id),
                "days_overdue": days_overdue,
                "success": whatsapp_sent,
            })

        # Fall back to SMS when WhatsApp is unavailable and we have a phone.
        if customer.phone and not whatsapp_sent:
            sms_config = await get_sms_config(db, invoice.organization_id)
            sms_sent = await send_sms(
                db,
                organization_id=invoice.organization_id,
                customer_id=customer.id,
                recipient=customer.phone,
                message=whatsapp_text,
                config=sms_config,
            )
            actions.append({
                "action": "sms_notification",
                "customer_id": str(customer.id),
                "invoice_id": str(invoice.id),
                "days_overdue": days_overdue,
                "success": sms_sent,
            })

        if should_suspend:
            sub_result = await db.execute(
                select(Subscription).where(
                    Subscription.id == invoice.subscription_id,
                    Subscription.status == "active",
                )
            )
            sub = sub_result.scalar_one_or_none()
            if sub:
                sub.status = "suspended"
                username = sub.provisioned_username
                if username:
                    for backend in get_all_backends():
                        net_result = await backend.suspend(username=username)
                        actions.append({
                            "action": "network_suspend",
                            "backend": backend.name,
                            "username": username,
                            "success": net_result.get("success", False),
                        })
                actions.append({
                    "action": "suspend",
                    "customer_id": str(customer.id),
                    "subscription_id": str(sub.id),
                    "invoice_id": str(invoice.id),
                    "days_overdue": days_overdue,
                })

        actions.append({
            "action": "reminder_sent",
            "stage": subject_prefix,
            "customer_id": str(customer.id),
            "invoice_id": str(invoice.id),
            "days_overdue": days_overdue,
        })

    await db.commit()
    return actions
