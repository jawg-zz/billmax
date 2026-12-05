"""Add routers, ip_pools and ip_assignments; link subscriptions to routers

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "routers",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, default=sa.text("gen_random_uuid()")),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("ip_address", sa.String(100), nullable=False),
        sa.Column("api_port", sa.Integer(), nullable=False, server_default=sa.text("8728")),
        sa.Column("username", sa.String(100), nullable=False),
        sa.Column("password_encrypted", sa.Text(), nullable=True),
        sa.Column("secret", sa.String(255), nullable=True),
        sa.Column("type", sa.String(50), nullable=False, server_default=sa.text("'mikrotik_routeros'")),
        sa.Column("location", sa.String(255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_routers_organization_id", "routers", ["organization_id"])

    op.add_column("subscriptions", sa.Column("router_id", UUID(as_uuid=True), nullable=True))
    op.add_column("subscriptions", sa.Column("assigned_ip", sa.String(50), nullable=True))
    op.create_foreign_key(
        "fk_subscriptions_router_id", "subscriptions", "routers", ["router_id"], ["id"]
    )
    op.create_index("ix_subscriptions_router_id", "subscriptions", ["router_id"])

    op.create_table(
        "ip_pools",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, default=sa.text("gen_random_uuid()")),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("router_id", UUID(as_uuid=True), sa.ForeignKey("routers.id"), nullable=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("subnet", sa.String(50), nullable=False),
        sa.Column("range_start", sa.String(50), nullable=False),
        sa.Column("range_end", sa.String(50), nullable=False),
        sa.Column("gateway", sa.String(50), nullable=True),
        sa.Column("dns_servers", sa.String(255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_ip_pools_organization_id", "ip_pools", ["organization_id"])
    op.create_index("ix_ip_pools_router_id", "ip_pools", ["router_id"])

    op.create_table(
        "ip_assignments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, default=sa.text("gen_random_uuid()")),
        sa.Column("organization_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("pool_id", UUID(as_uuid=True), sa.ForeignKey("ip_pools.id"), nullable=False),
        sa.Column("ip_address", sa.String(50), nullable=False),
        sa.Column("mac_address", sa.String(50), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'allocated'")),
        sa.Column("customer_id", UUID(as_uuid=True), sa.ForeignKey("customers.id"), nullable=True),
        sa.Column("subscription_id", UUID(as_uuid=True), sa.ForeignKey("subscriptions.id"), nullable=True),
        sa.Column("cpe_device_id", UUID(as_uuid=True), sa.ForeignKey("cpe_devices.id"), nullable=True),
        sa.Column("description", sa.String(255), nullable=True),
        sa.Column("allocated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_ip_assignments_organization_id", "ip_assignments", ["organization_id"])
    op.create_index("ix_ip_assignments_pool_id", "ip_assignments", ["pool_id"])
    op.create_index("ix_ip_assignments_ip_address", "ip_assignments", ["ip_address"])
    op.create_index("ix_ip_assignments_status", "ip_assignments", ["status"])
    op.create_index("ix_ip_assignments_customer_id", "ip_assignments", ["customer_id"])
    op.create_index("ix_ip_assignments_subscription_id", "ip_assignments", ["subscription_id"])
    op.create_index("ix_ip_assignments_cpe_device_id", "ip_assignments", ["cpe_device_id"])


def downgrade() -> None:
    op.drop_table("ip_assignments")

    op.drop_index("ix_ip_pools_router_id", table_name="ip_pools")
    op.drop_index("ix_ip_pools_organization_id", table_name="ip_pools")
    op.drop_table("ip_pools")

    op.drop_index("ix_subscriptions_router_id", table_name="subscriptions")
    op.drop_constraint("fk_subscriptions_router_id", "subscriptions", type_="foreignkey")
    op.drop_column("subscriptions", "assigned_ip")
    op.drop_column("subscriptions", "router_id")

    op.drop_index("ix_routers_organization_id", table_name="routers")
    op.drop_table("routers")
