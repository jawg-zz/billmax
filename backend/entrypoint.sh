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
    # Decide between a truly empty database and an existing one by inspecting
    # the physical schema directly. Alembic introspection works across dialects
    # and does not depend on a possibly incorrect previous stamp.
    DB_STATE=$(python - <<'PY'
import asyncio

from sqlalchemy import inspect, text

from app.database import engine


def _probe(sync_conn):
    inspector = inspect(sync_conn)
    has_base_schema = inspector.has_table("organizations")
    has_version = False
    if inspector.has_table("alembic_version"):
        row = sync_conn.execute(text("SELECT 1 FROM alembic_version LIMIT 1")).first()
        has_version = row is not None
    return has_base_schema, has_version


async def _main():
    async with engine.connect() as conn:
        has_base_schema, has_version = await conn.run_sync(_probe)
    print(f"{int(has_base_schema)} {int(has_version)}")


asyncio.run(_main())
PY
    )
    BASE_SCHEMA=${DB_STATE% *}
    HAS_VERSION=${DB_STATE#* }

    if [ "$BASE_SCHEMA" = "0" ] && [ "$HAS_VERSION" = "0" ]; then
        log "Fresh database (no version row, no base schema) — creating all tables from metadata and stamping head."
        python - <<'PY'
import asyncio

from app.init_db import create_tables

asyncio.run(create_tables())
PY
        alembic stamp head
    else
        log "Existing database (base schema=$BASE_SCHEMA, version row=$HAS_VERSION) — running 'alembic upgrade head' (idempotent)."
        alembic upgrade head
    fi

    log "Initializing database (verify tables, seed only when empty)..."
    python -m app.init_db
fi

log "Starting server..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
