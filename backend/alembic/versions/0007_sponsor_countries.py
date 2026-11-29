"""canonical_companies.sponsor_countries: where each company can sponsor now (denormalised)

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-29
"""

from collections import defaultdict
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("canonical_companies") as batch:
        batch.add_column(
            sa.Column("sponsor_countries", sa.String(length=64), server_default="", nullable=False)
        )

    # Backfill from the signals already stored (same rule as app.entities.presence).
    bind = op.get_bind()
    current: dict[int, set[str]] = defaultdict(set)
    for cid, country in bind.execute(
        sa.text("SELECT company_id, country FROM sponsorship_signals WHERE can_sponsor")
    ):
        current[cid].add(country)
    rows = [{"id": cid, "v": ",".join(sorted(cs))} for cid, cs in current.items()]
    if rows:
        bind.execute(sa.text("UPDATE canonical_companies SET sponsor_countries = :v WHERE id = :id"), rows)


def downgrade() -> None:
    with op.batch_alter_table("canonical_companies") as batch:
        batch.drop_column("sponsor_countries")
