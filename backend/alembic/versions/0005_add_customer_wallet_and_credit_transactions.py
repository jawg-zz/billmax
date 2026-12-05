"""Add customer wallet balance and credit transaction ledger

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "customers",
        sa.Column(
            "wallet_balance",
            sa.Numeric(12, 2),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )

    op.create_table(
        "customer_credit_transactions",
        sa.Column(
            "id",
            UUID(as_uuid=True),
            primary_key=True,
            default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "customer_id",
            UUID(as_uuid=True),
            sa.ForeignKey("customers.id"),
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            UUID(as_uuid=True),
            sa.ForeignKey("organizations.id"),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("balance_after", sa.Numeric(12, 2), nullable=False),
        sa.Column("transaction_type", sa.String(20), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("reference_id", sa.String(100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_customer_credit_transactions_customer_id",
        "customer_credit_transactions",
        ["customer_id"],
    )
    op.create_index(
        "ix_customer_credit_transactions_organization_id",
        "customer_credit_transactions",
        ["organization_id"],
    )
    op.create_index(
        "ix_customer_credit_transactions_reference_id",
        "customer_credit_transactions",
        ["reference_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_customer_credit_transactions_reference_id",
        table_name="customer_credit_transactions",
    )
    op.drop_index(
        "ix_customer_credit_transactions_organization_id",
        table_name="customer_credit_transactions",
    )
    op.drop_index(
        "ix_customer_credit_transactions_customer_id",
        table_name="customer_credit_transactions",
    )
    op.drop_table("customer_credit_transactions")
    op.drop_column("customers", "wallet_balance")
