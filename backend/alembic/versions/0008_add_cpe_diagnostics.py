"""Add last-known diagnostics fields to cpe_devices

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from helpers import has_column

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()

    if not has_column(bind, "cpe_devices", "last_seen"):
        op.add_column(
            "cpe_devices",
            sa.Column("last_seen", sa.DateTime(timezone=True), nullable=True),
        )
    if not has_column(bind, "cpe_devices", "last_latency_ms"):
        op.add_column(
            "cpe_devices",
            sa.Column("last_latency_ms", sa.Float(), nullable=True),
        )
    if not has_column(bind, "cpe_devices", "last_online"):
        op.add_column(
            "cpe_devices",
            sa.Column("last_online", sa.Boolean(), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()

    if has_column(bind, "cpe_devices", "last_online"):
        op.drop_column("cpe_devices", "last_online")
    if has_column(bind, "cpe_devices", "last_latency_ms"):
        op.drop_column("cpe_devices", "last_latency_ms")
    if has_column(bind, "cpe_devices", "last_seen"):
        op.drop_column("cpe_devices", "last_seen")
