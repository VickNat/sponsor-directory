"""billing_payments: Pro passes bought through the payment provider (Dodo Payments)

One row per payment, so a webhook delivered twice grants the pass once, and a refund knows which
pass (how many days) to take back.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "billing_payments",
        sa.Column("payment_id", sa.String(64), primary_key=True),
        sa.Column("provider", sa.String(16), nullable=False, server_default="dodo"),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("auth_user.id", ondelete="SET NULL"), nullable=True),
        sa.Column("product_id", sa.String(64), nullable=False),
        sa.Column("days", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=True),  # smallest currency unit
        sa.Column("currency", sa.String(3), nullable=True),
        sa.Column("status", sa.String(12), nullable=False, server_default="paid"),  # paid | refunded
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
    )
    op.create_index("ix_billing_payments_user", "billing_payments", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_billing_payments_user", table_name="billing_payments")
    op.drop_table("billing_payments")
