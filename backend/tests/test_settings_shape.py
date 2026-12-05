"""Regression tests: settings API must return the nested shape clients use."""

import uuid

import pytest

from app.api.v1.settings import SettingsUpdate, get_settings, update_settings
from app.models.organization import Organization
from app.models.user import User


async def _seed_admin(db):
    org_id, user_id = uuid.uuid4(), uuid.uuid4()
    db.add(Organization(id=org_id, name="Test ISP"))
    db.add(
        User(
            id=user_id,
            email="admin@example.com",
            hashed_password="x",
            role="admin",
            is_active=True,
            is_superuser=False,
            is_verified=True,
            organization_id=org_id,
        )
    )
    await db.commit()
    return (
        await db.get(User, user_id),
    )


@pytest.mark.asyncio
async def test_settings_response_is_nested(db_session):
    (admin,) = await _seed_admin(db_session)

    response = await get_settings(db_session, admin)

    assert response["config"]["mpesa"]["environment"] == "sandbox"
    assert response["config"]["billing"]["vat_rate"] == 16.0
    assert response["config"]["email"]["smtp_host"] == "localhost"
    assert response["config"]["provisioning"]["backend"] == "mock"


@pytest.mark.asyncio
async def test_settings_nested_update_preserves_sibling_defaults(db_session):
    (admin,) = await _seed_admin(db_session)

    await update_settings(
        SettingsUpdate(config={"billing": {"vat_rate": 18.0}}), db_session, admin
    )
    response = await get_settings(db_session, admin)

    assert response["config"]["billing"]["vat_rate"] == 18.0
    assert response["config"]["billing"]["invoice_due_days"] == 7
    assert response["config"]["mpesa"]["environment"] == "sandbox"
