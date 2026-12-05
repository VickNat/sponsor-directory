"""user_plans and pro_waitlist

user_plans: who has Pro and until when. Granted by hand for now (`cli plans grant`); a payment
provider's webhook will write the same rows. No row, or a past period_end, means Free.
pro_waitlist: people who asked to hear when Pro can be bought.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "user_plans",
        sa.Column("user_id", sa.String(64), sa.ForeignKey("auth_user.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("plan", sa.String(16), nullable=False, server_default="pro"),
        sa.Column("source", sa.String(16), nullable=False, server_default="manual"),  # manual | paddle
        sa.Column("period_end", TS, nullable=True),  # NULL: no end
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
    )
    op.create_table(
        "pro_waitlist",
        sa.Column("user_id", sa.String(64), sa.ForeignKey("auth_user.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("country", sa.String(2), nullable=False, server_default=""),  # where they are, for pricing
        sa.Column("created_at", TS, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("pro_waitlist")
    op.drop_table("user_plans")
