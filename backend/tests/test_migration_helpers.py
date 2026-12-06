"""Unit tests for the idempotency helpers used by the Alembic migrations.

They run against an in-memory SQLite database so no external services are
required, exercising the same introspection code Postgres uses at deploy time.
"""

import importlib.util
from pathlib import Path

from sqlalchemy import create_engine, text

_HELPERS_PATH = Path(__file__).resolve().parents[1] / "alembic" / "helpers.py"
_spec = importlib.util.spec_from_file_location("alembic_helpers", _HELPERS_PATH)
helpers = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(helpers)


def _make_engine():
    return create_engine("sqlite://")


def test_has_table():
    engine = _make_engine()
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE widgets (id INTEGER PRIMARY KEY, name VARCHAR(50))"))
        assert helpers.has_table(conn, "widgets") is True
        assert helpers.has_table(conn, "missing_table") is False


def test_has_column():
    engine = _make_engine()
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE widgets (id INTEGER PRIMARY KEY, name VARCHAR(50))"))
        assert helpers.has_column(conn, "widgets", "name") is True
        assert helpers.has_column(conn, "widgets", "missing_column") is False
        assert helpers.has_column(conn, "missing_table", "name") is False


def test_has_index():
    engine = _make_engine()
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE widgets (id INTEGER PRIMARY KEY, name VARCHAR(50))"))
        conn.execute(text("CREATE INDEX ix_widgets_name ON widgets (name)"))
        assert helpers.has_index(conn, "widgets", "ix_widgets_name") is True
        assert helpers.has_index(conn, "widgets", "ix_widgets_missing") is False
        assert helpers.has_index(conn, "missing_table", "ix_widgets_name") is False


def test_has_constraint():
    engine = _make_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE widgets ("
                "id INTEGER PRIMARY KEY, "
                "code VARCHAR(50), "
                "CONSTRAINT uq_widgets_code UNIQUE (code))"
            )
        )
        assert helpers.has_constraint(conn, "widgets", "uq_widgets_code", type_="unique") is True
        assert helpers.has_constraint(conn, "widgets", "uq_missing", type_="unique") is False
        assert helpers.has_constraint(conn, "missing_table", "uq_widgets_code") is False


def test_column_added_once():
    engine = _make_engine()
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE widgets (id INTEGER PRIMARY KEY)"))
        if not helpers.has_column(conn, "widgets", "name"):
            conn.execute(text("ALTER TABLE widgets ADD COLUMN name VARCHAR(50)"))
        if not helpers.has_column(conn, "widgets", "name"):
            conn.execute(text("ALTER TABLE widgets ADD COLUMN name VARCHAR(50)"))
        assert helpers.has_column(conn, "widgets", "name") is True
