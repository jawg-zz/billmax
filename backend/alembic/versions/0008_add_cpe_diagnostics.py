"""Add last-known diagnostics fields to cpe_devices

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "cpe_devices",
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "cpe_devices",
        sa.Column("last_latency_ms", sa.Float(), nullable=True),
    )
    op.add_column(
        "cpe_devices",
        sa.Column("last_online", sa.Boolean(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("cpe_devices", "last_online")
    op.drop_column("cpe_devices", "last_latency_ms")
    op.drop_column("cpe_devices", "last_seen")
