"""Add hotspot vouchers and M-Pesa payment reference

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "hotspot_vouchers",
        sa.Column(
            "id",
            UUID(as_uuid=True),
            primary_key=True,
            default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "organization_id",
            UUID(as_uuid=True),
            sa.ForeignKey("organizations.id"),
            nullable=False,
        ),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column(
            "plan_name", sa.String(100), nullable=False, server_default=sa.text("'Hotspot'")
        ),
        sa.Column("data_limit_mb", sa.Integer(), nullable=True),
        sa.Column("time_limit_minutes", sa.Integer(), nullable=True),
        sa.Column("price", sa.Numeric(12, 2), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "status", sa.String(20), nullable=False, server_default=sa.text("'unused'")
        ),
        sa.Column("batch_id", UUID(as_uuid=True), nullable=False),
        sa.Column(
            "customer_id", UUID(as_uuid=True), sa.ForeignKey("customers.id"), nullable=True
        ),
        sa.Column("phone", sa.String(20), nullable=True),
        sa.Column("mpesa_transaction_id", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_hotspot_vouchers_code", "hotspot_vouchers", ["code"], unique=True
    )
    op.create_index(
        "ix_hotspot_vouchers_organization_id", "hotspot_vouchers", ["organization_id"]
    )
    op.create_index("ix_hotspot_vouchers_status", "hotspot_vouchers", ["status"])
    op.create_index("ix_hotspot_vouchers_batch_id", "hotspot_vouchers", ["batch_id"])
    op.create_index(
        "ix_hotspot_vouchers_customer_id", "hotspot_vouchers", ["customer_id"]
    )

    op.add_column(
        "mpesa_transactions", sa.Column("payment_reference", sa.String(100), nullable=True)
    )
    op.create_index(
        "ix_mpesa_transactions_payment_reference",
        "mpesa_transactions",
        ["payment_reference"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_mpesa_transactions_payment_reference", table_name="mpesa_transactions"
    )
    op.drop_column("mpesa_transactions", "payment_reference")

    op.drop_index("ix_hotspot_vouchers_customer_id", table_name="hotspot_vouchers")
    op.drop_index("ix_hotspot_vouchers_batch_id", table_name="hotspot_vouchers")
    op.drop_index("ix_hotspot_vouchers_status", table_name="hotspot_vouchers")
    op.drop_index("ix_hotspot_vouchers_organization_id", table_name="hotspot_vouchers")
    op.drop_index("ix_hotspot_vouchers_code", table_name="hotspot_vouchers")
    op.drop_table("hotspot_vouchers")
