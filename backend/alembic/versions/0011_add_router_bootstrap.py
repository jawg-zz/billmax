"""Add router bootstrap state fields

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from helpers import has_column

revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()

    if not has_column(bind, "routers", "bootstrap_entries"):
        op.add_column(
            "routers",
            sa.Column("bootstrap_entries", sa.JSON(), nullable=True),
        )
    if not has_column(bind, "routers", "bootstrap_applied_at"):
        op.add_column(
            "routers",
            sa.Column(
                "bootstrap_applied_at",
                sa.DateTime(timezone=True),
                nullable=True,
            ),
        )


def downgrade() -> None:
    bind = op.get_bind()

    if has_column(bind, "routers", "bootstrap_applied_at"):
        op.drop_column("routers", "bootstrap_applied_at")
    if has_column(bind, "routers", "bootstrap_entries"):
        op.drop_column("routers", "bootstrap_entries")
