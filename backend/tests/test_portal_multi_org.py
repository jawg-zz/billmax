"""Regression tests for portal registration/login with multiple active orgs."""

import uuid
from datetime import date, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.api.v1.portal import PortalLoginRequest, portal_login
from app.api.v1.portal_register import (
    PortalRegisterRequest,
    portal_register,
    portal_register_plans,
    portal_registration_status,
)
from app.models.customer import Customer
from app.models.organization import Organization
from app.models.plan import Plan
from app.utils.security import hash_password


async def _seed_org_with_plan(db, name: str):
    org_id, plan_id = uuid.uuid4(), uuid.uuid4()
    db.add(Organization(id=org_id, name=name, is_active=True))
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
            is_active=True,
        )
    )
    return org_id, plan_id


@pytest.mark.asyncio
async def test_registration_plans_does_not_crash_with_multiple_active_orgs(db_session):
    org_a, plan_a = await _seed_org_with_plan(db_session, "ISP A")
    org_b, plan_b = await _seed_org_with_plan(db_session, "ISP B")
    await db_session.commit()

    plans = await portal_register_plans(org_id=None, db=db_session)

    assert {p["id"] for p in plans} == {str(plan_a), str(plan_b)}


@pytest.mark.asyncio
async def test_registration_scopes_org_from_selected_plan(db_session):
    org_a, _ = await _seed_org_with_plan(db_session, "ISP A")
    org_b, plan_b = await _seed_org_with_plan(db_session, "ISP B")
    await db_session.commit()

    request = PortalRegisterRequest(
        first_name="Jane",
        last_name="Doe",
        phone="0712345678",
        password="secret",
        plan_id=plan_b,
    )

    result = await portal_register(request, db_session)

    customer = (
        await db_session.execute(
            select(Customer).where(Customer.id == uuid.UUID(result["customer_id"]))
        )
    ).scalar_one()
    assert customer.organization_id == org_b


@pytest.mark.asyncio
async def test_registration_without_org_id_uses_plan_org_not_first_active_org(db_session):
    org_a, _ = await _seed_org_with_plan(db_session, "ISP A")
    org_b, plan_b = await _seed_org_with_plan(db_session, "ISP B")
    await db_session.commit()
    # Sanity: org A is the first active org.
    first = (
        await db_session.execute(
            select(Organization).where(Organization.is_active == True).order_by(Organization.id)
        )
    ).scalars().first()
    assert first is not None and first.id in (org_a, org_b)

    request = PortalRegisterRequest(
        first_name="John",
        last_name="Doe",
        phone="0799999999",
        password="secret",
        plan_id=plan_b,
    )
    result = await portal_register(request, db_session)

    customer = (
        await db_session.execute(
            select(Customer).where(Customer.id == uuid.UUID(result["customer_id"]))
        )
    ).scalar_one()
    assert customer.organization_id == org_b


@pytest.mark.asyncio
async def test_registration_status_handles_duplicate_phone_across_orgs(db_session):
    org_a, _ = await _seed_org_with_plan(db_session, "ISP A")
    org_b, _ = await _seed_org_with_plan(db_session, "ISP B")
    for org_id in (org_a, org_b):
        db_session.add(
            Customer(
                organization_id=org_id,
                first_name="Jane",
                last_name="Doe",
                phone="0711111111",
                status="pending",
            )
        )
    await db_session.commit()

    with pytest.raises(HTTPException) as exc_info:
        await portal_registration_status(phone="0711111111", db=db_session)

    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_login_can_scope_to_requested_org(db_session):
    org_a, _ = await _seed_org_with_plan(db_session, "ISP A")
    org_b, _ = await _seed_org_with_plan(db_session, "ISP B")
    password = hash_password("secret")
    for org_id, first_name in ((org_a, "Alice"), (org_b, "Bob")):
        db_session.add(
            Customer(
                organization_id=org_id,
                first_name=first_name,
                last_name="Doe",
                phone="0722222222",
                status="active",
                portal_password=password,
            )
        )
    await db_session.commit()

    result = await portal_login(
        PortalLoginRequest(phone="0722222222", password="secret", org_id=org_b),
        db_session,
    )

    assert result["customer"]["first_name"] == "Bob"


@pytest.mark.asyncio
async def test_login_without_org_id_rejects_ambiguous_credentials_across_orgs(db_session):
    org_a, _ = await _seed_org_with_plan(db_session, "ISP A")
    org_b, _ = await _seed_org_with_plan(db_session, "ISP B")
    password = hash_password("secret")
    for org_id, first_name in ((org_a, "Alice"), (org_b, "Bob")):
        db_session.add(
            Customer(
                organization_id=org_id,
                first_name=first_name,
                last_name="Doe",
                phone="0733333333",
                status="active",
                portal_password=password,
            )
        )
    await db_session.commit()

    with pytest.raises(HTTPException) as exc_info:
        await portal_login(
            PortalLoginRequest(phone="0733333333", password="secret"),
            db_session,
        )

    assert exc_info.value.status_code == 400
    assert "multiple organizations" in exc_info.value.detail.lower()
