"""Shared test fixtures.

The production database is PostgreSQL, but the unit/integration tests run on
an in-memory SQLite database so they need no external services.  PostgreSQL's
JSONB type is mapped to plain JSON for SQLite.
"""

import pytest
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles

from app.database import Base

import app.models  # noqa: F401  (register every model on Base.metadata)


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(element, compiler, **kw):  # pragma: no cover - tiny shim
    return "JSON"


@pytest.fixture
async def db_session():
    pytest.importorskip("aiosqlite")

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    async with session_factory() as session:
        yield session

    await engine.dispose()
