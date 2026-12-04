"""canonical_companies.tech_segment: software | hardware | it_services | fintech

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("canonical_companies") as batch:
        batch.add_column(sa.Column("tech_segment", sa.String(length=32), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("canonical_companies") as batch:
        batch.drop_column("tech_segment")
