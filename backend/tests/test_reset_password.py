"""Tests for the admin password reset CLI (``python -m app.reset_password``)."""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.organization import Organization
from app.models.user import User
from app.reset_password import reset_password
from app.utils.security import hash_password, verify_password

import app.models  # noqa: F401  (register every model on Base.metadata)


@pytest.fixture
async def session_factory():
    pytest.importorskip("aiosqlite")

    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    try:
        yield factory
    finally:
        await engine.dispose()


async def _add_org(factory, name="Safe Deploy ISP"):
    org = Organization(id=uuid.uuid4(), name=name)
    async with factory() as db:
        db.add(org)
        await db.commit()
    return org


async def _add_user(factory, org, email, password, **overrides):
    user = User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password(password),
        organization_id=org.id,
        **overrides,
    )
    async with factory() as db:
        db.add(user)
        await db.commit()
    return user


@pytest.mark.asyncio
async def test_reset_existing_user_changes_password(session_factory):
    org = await _add_org(session_factory)
    await _add_user(
        session_factory,
        org,
        "admin@example.com",
        "old-password",
        is_active=False,
        is_verified=False,
    )

    rc = await reset_password(
        "admin@example.com", "new-password", session_factory=session_factory
    )

    assert rc == 0
    async with session_factory() as db:
        user = (
            await db.execute(
                select(User).where(User.email == "admin@example.com")
            )
        ).scalars().first()

    assert user is not None
    assert verify_password("new-password", user.hashed_password)
    assert not verify_password("old-password", user.hashed_password)
    assert user.is_active is True
    assert user.is_verified is True


@pytest.mark.asyncio
async def test_unknown_email_errors_without_create(session_factory):
    org = await _add_org(session_factory)
    await _add_user(session_factory, org, "admin@example.com", "old-password")

    rc = await reset_password(
        "missing@example.com", "new-password", session_factory=session_factory
    )

    assert rc == 1
    async with session_factory() as db:
        users = (await db.execute(select(User))).scalars().all()
    assert [u.email for u in users] == ["admin@example.com"]


@pytest.mark.asyncio
async def test_unknown_email_with_create_makes_admin_in_org(session_factory):
    org = await _add_org(session_factory)

    rc = await reset_password(
        "newadmin@example.com",
        "new-password",
        create=True,
        session_factory=session_factory,
    )

    assert rc == 0
    async with session_factory() as db:
        user = (
            await db.execute(
                select(User).where(User.email == "newadmin@example.com")
            )
        ).scalars().first()

    assert user is not None
    assert user.is_active is True
    assert user.is_verified is True
    assert user.is_superuser is True
    assert user.role == "admin"
    assert user.organization_id == org.id
    assert verify_password("new-password", user.hashed_password)


@pytest.mark.asyncio
async def test_create_without_organization_errors(session_factory):
    rc = await reset_password(
        "newadmin@example.com",
        "new-password",
        create=True,
        session_factory=session_factory,
    )

    assert rc == 1
    async with session_factory() as db:
        users = (await db.execute(select(User))).scalars().all()
    assert users == []
