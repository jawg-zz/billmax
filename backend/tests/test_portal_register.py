"""Regression test: portal registration must not accept another org's plan."""

import uuid

import pytest
from fastapi import HTTPException

from app.api.v1.portal_register import PortalRegisterRequest, portal_register
from app.models.organization import Organization
from app.models.plan import Plan


@pytest.mark.asyncio
async def test_registration_rejects_plan_from_another_organization(db_session):
    org_a, org_b, plan_b = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

    db_session.add(Organization(id=org_a, name="ISP A"))
    db_session.add(Organization(id=org_b, name="ISP B"))
    db_session.add(
        Plan(
            id=plan_b,
            organization_id=org_b,
            name="Other ISP Plan",
            type="fiber",
            download_speed_mbps=10,
            upload_speed_mbps=10,
            price=2000,
            setup_fee=0,
            billing_cycle="monthly",
            is_active=True,
        )
    )
    await db_session.commit()

    request = PortalRegisterRequest(
        first_name="Jane",
        last_name="Doe",
        phone="0712345678",
        password="secret",
        plan_id=plan_b,
        org_id=org_a,
    )

    with pytest.raises(HTTPException) as exc_info:
        await portal_register(request, db_session)

    assert exc_info.value.status_code == 404
