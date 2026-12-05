"""Regression test: list_users must be scoped to the caller's organization."""

import uuid

import pytest

from app.api.v1.auth import list_users
from app.models.organization import Organization
from app.models.user import User


@pytest.mark.asyncio
async def test_list_users_only_returns_callers_organization(db_session):
    org_a, org_b = uuid.uuid4(), uuid.uuid4()
    admin_a_id, user_a_id, user_b_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    db_session.add(Organization(id=org_a, name="ISP A"))
    db_session.add(Organization(id=org_b, name="ISP B"))
    db_session.add(
        User(
            id=admin_a_id,
            email="admin-a@example.com",
            hashed_password="x",
            role="admin",
            is_active=True,
            is_superuser=False,
            is_verified=True,
            organization_id=org_a,
        )
    )
    db_session.add(
        User(
            id=user_a_id,
            email="staff-a@example.com",
            hashed_password="x",
            role="support",
            is_active=True,
            is_superuser=False,
            is_verified=True,
            organization_id=org_a,
        )
    )
    db_session.add(
        User(
            id=user_b_id,
            email="staff-b@example.com",
            hashed_password="x",
            role="support",
            is_active=True,
            is_superuser=False,
            is_verified=True,
            organization_id=org_b,
        )
    )
    await db_session.commit()

    admin_a = await db_session.get(User, admin_a_id)
    users = await list_users(skip=0, limit=100, db=db_session, user=admin_a)

    assert {user.id for user in users} == {admin_a_id, user_a_id}
