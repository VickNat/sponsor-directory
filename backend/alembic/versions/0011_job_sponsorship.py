"""jobs.sponsorship / sponsorship_note / relocation: what each posting says about visas

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("jobs") as batch:
        batch.add_column(sa.Column("sponsorship", sa.String(length=16), nullable=True))
        batch.add_column(sa.Column("sponsorship_note", sa.String(length=320), nullable=True))
        batch.add_column(sa.Column("relocation", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("jobs") as batch:
        batch.drop_column("relocation")
        batch.drop_column("sponsorship_note")
        batch.drop_column("sponsorship")
