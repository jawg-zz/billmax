"""Add customer wallet balance and credit transaction ledger

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from helpers import has_column, has_index, has_table

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()

    if not has_column(bind, "customers", "wallet_balance"):
        op.add_column(
            "customers",
            sa.Column(
                "wallet_balance",
                sa.Numeric(12, 2),
                nullable=False,
                server_default=sa.text("0"),
            ),
        )

    if not has_table(bind, "customer_credit_transactions"):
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

    for index_name, columns in (
        ("ix_customer_credit_transactions_customer_id", ["customer_id"]),
        ("ix_customer_credit_transactions_organization_id", ["organization_id"]),
        ("ix_customer_credit_transactions_reference_id", ["reference_id"]),
    ):
        if not has_index(bind, "customer_credit_transactions", index_name):
            op.create_index(index_name, "customer_credit_transactions", columns)


def downgrade() -> None:
    bind = op.get_bind()

    for index_name, columns in (
        ("ix_customer_credit_transactions_reference_id", ["reference_id"]),
        ("ix_customer_credit_transactions_organization_id", ["organization_id"]),
        ("ix_customer_credit_transactions_customer_id", ["customer_id"]),
    ):
        if has_index(bind, "customer_credit_transactions", index_name):
            op.drop_index(index_name, table_name="customer_credit_transactions")

    if has_table(bind, "customer_credit_transactions"):
        op.drop_table("customer_credit_transactions")

    if has_column(bind, "customers", "wallet_balance"):
        op.drop_column("customers", "wallet_balance")
