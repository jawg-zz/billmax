"""Add router TLS flag and health tracking fields

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from helpers import has_column

revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()

    if not has_column(bind, "routers", "use_tls"):
        op.add_column(
            "routers",
            sa.Column(
                "use_tls",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
        )
    if not has_column(bind, "routers", "last_seen_at"):
        op.add_column(
            "routers",
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not has_column(bind, "routers", "last_status"):
        op.add_column(
            "routers",
            sa.Column("last_status", sa.String(20), nullable=True),
        )
    if not has_column(bind, "routers", "last_error"):
        op.add_column(
            "routers",
            sa.Column("last_error", sa.Text(), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()

    if has_column(bind, "routers", "last_error"):
        op.drop_column("routers", "last_error")
    if has_column(bind, "routers", "last_status"):
        op.drop_column("routers", "last_status")
    if has_column(bind, "routers", "last_seen_at"):
        op.drop_column("routers", "last_seen_at")
    if has_column(bind, "routers", "use_tls"):
        op.drop_column("routers", "use_tls")
