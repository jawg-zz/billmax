"""Add hotspot device authorization fields

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from helpers import has_column

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()

    if not has_column(bind, "hotspot_vouchers", "authorized_mac"):
        op.add_column(
            "hotspot_vouchers",
            sa.Column("authorized_mac", sa.String(32), nullable=True),
        )
    if not has_column(bind, "hotspot_vouchers", "authorized_ip"):
        op.add_column(
            "hotspot_vouchers",
            sa.Column("authorized_ip", sa.String(64), nullable=True),
        )
    if not has_column(bind, "hotspot_vouchers", "router_id"):
        op.add_column(
            "hotspot_vouchers",
            sa.Column(
                "router_id",
                UUID(as_uuid=True),
                sa.ForeignKey("routers.id"),
                nullable=True,
            ),
        )


def downgrade() -> None:
    bind = op.get_bind()

    if has_column(bind, "hotspot_vouchers", "router_id"):
        op.drop_column("hotspot_vouchers", "router_id")
    if has_column(bind, "hotspot_vouchers", "authorized_ip"):
        op.drop_column("hotspot_vouchers", "authorized_ip")
    if has_column(bind, "hotspot_vouchers", "authorized_mac"):
        op.drop_column("hotspot_vouchers", "authorized_mac")
