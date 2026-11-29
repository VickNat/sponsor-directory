"""uscis_tax_ids: Tax IDs behind each company's USCIS filing names (for probing respellings)

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "uscis_tax_ids",
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("tax_id", sa.String(length=8), nullable=False),
        sa.Column("approvals", sa.Integer(), nullable=False),
        sa.Column("discovered_from", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["canonical_companies.id"],
                                name=op.f("fk_uscis_tax_ids_company_id_canonical_companies"),
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("company_id", "tax_id", name="pk_uscis_tax_ids"),
    )
    op.create_index("ix_uscis_tax_ids_tax_id", "uscis_tax_ids", ["tax_id"])


def downgrade() -> None:
    op.drop_index("ix_uscis_tax_ids_tax_id", table_name="uscis_tax_ids")
    op.drop_table("uscis_tax_ids")
