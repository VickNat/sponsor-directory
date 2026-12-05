"""partner_clicks: clicks on partner links (/go/<partner>), counted per day

Only counts: no user, IP or cookie, so the numbers can't be tied to a person.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "partner_clicks",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("partner", sa.String(32), nullable=False),
        sa.Column("placement", sa.String(32), nullable=False),
        sa.Column("country", sa.String(2), nullable=False, server_default=""),
        sa.Column("clicks", sa.Integer(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("day", "partner", "placement", "country", name="pk_partner_clicks"),
    )


def downgrade() -> None:
    op.drop_table("partner_clicks")
