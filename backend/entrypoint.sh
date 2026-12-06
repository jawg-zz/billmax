#!/bin/sh
set -e

export PYTHONPATH=/app

log() {
    echo "[entrypoint] $*"
}

log "Waiting for the database to accept connections..."
python - <<'PY'
import asyncio

from app.init_db import wait_for_db

asyncio.run(wait_for_db())
PY

if [ "${SKIP_MIGRATIONS:-0}" = "1" ]; then
    log "SKIP_MIGRATIONS=1 — skipping migrations and seeding (emergency start)."
else
    # Probe the schema directly so the branch does not depend on a previous
    # (possibly incorrect) alembic stamp. SQLAlchemy introspection works across
    # dialects instead of relying on Postgres-only catalog queries.
    DB_STATE=$(python - <<'PY'
import asyncio

from sqlalchemy import inspect

from app.database import engine


def _probe(sync_conn):
    inspector = inspect(sync_conn)
    has_base_schema = inspector.has_table("organizations")
    schema_at_head = False
    if inspector.has_table("cpe_devices"):
        columns = {col["name"] for col in inspector.get_columns("cpe_devices")}
        # last_seen is added by the latest migration (0008); its presence means
        # the physical schema already matches the current SQLAlchemy metadata.
        schema_at_head = "last_seen" in columns
    return has_base_schema, schema_at_head


async def _main():
    async with engine.connect() as conn:
        has_base_schema, schema_at_head = await conn.run_sync(_probe)
    print(f"{int(has_base_schema)} {int(schema_at_head)}")


asyncio.run(_main())
PY
    )
    BASE_SCHEMA=${DB_STATE% *}
    SCHEMA_AT_HEAD=${DB_STATE#* }

    HEAD_REV=$(alembic heads 2>/dev/null | awk 'NF { print $1; exit }')
    CURRENT_REV=$(alembic current 2>/dev/null | awk 'NF { print $1; exit }')

    if [ -n "$CURRENT_REV" ]; then
        if [ "$CURRENT_REV" = "$HEAD_REV" ]; then
            log "Alembic revision '$CURRENT_REV' is already at head — 'alembic upgrade head' is a no-op."
            alembic upgrade head
        elif [ "$SCHEMA_AT_HEAD" = "1" ]; then
            log "Alembic revision '$CURRENT_REV' is behind head '$HEAD_REV', but the schema already matches head (left behind by a previous backwards stamp). Stamping head to repair the version table."
            alembic stamp head
            alembic upgrade head
        else
            log "Alembic revision '$CURRENT_REV' is recorded — running 'alembic upgrade head' (never stamping backwards)."
            alembic upgrade head
        fi
    elif [ "$BASE_SCHEMA" = "1" ]; then
        if [ "$SCHEMA_AT_HEAD" = "1" ]; then
            log "Base schema (organizations table) exists with head columns but no alembic revision — stamping head."
            alembic stamp head
            alembic upgrade head
        else
            log "Base schema (organizations table) exists but no alembic revision — stamping 0003 once, then upgrading to head."
            alembic stamp 0003
            alembic upgrade head
        fi
    else
        log "Empty database — creating all tables from current SQLAlchemy metadata, then stamping head."
        python - <<'PY'
import asyncio

from app.init_db import create_tables

asyncio.run(create_tables())
PY
        alembic stamp head
    fi

    log "Initializing database (verify tables, seed only when empty)..."
    python -m app.init_db
fi

log "Starting server..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
