"""USCIS H-1B volumes: uscis_petitioners, uscis_petitioner_years; canonical_companies.hq_region

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("canonical_companies") as batch:
        batch.add_column(sa.Column("hq_region", sa.String(length=64), nullable=True))

    op.create_table(
        "uscis_petitioners",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("state", sa.String(length=8), nullable=True),
        sa.Column("city", sa.String(length=128), nullable=True),
        sa.Column("method", sa.String(length=16), nullable=False),
        sa.Column("discovered_from", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["canonical_companies.id"],
                                name=op.f("fk_uscis_petitioners_company_id_canonical_companies"),
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_uscis_petitioners")),
        sa.UniqueConstraint("name", name=op.f("uq_uscis_petitioners_name")),
    )
    op.create_index("ix_uscis_petitioners_company", "uscis_petitioners", ["company_id"])

    op.create_table(
        "uscis_petitioner_years",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("petitioner_id", sa.Integer(), nullable=False),
        sa.Column("fiscal_year", sa.Integer(), nullable=False),
        sa.Column("approvals_new", sa.Integer(), nullable=False),
        sa.Column("approvals_total", sa.Integer(), nullable=False),
        sa.Column("denials_total", sa.Integer(), nullable=False),
        sa.Column("measures", sa.JSON(), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["petitioner_id"], ["uscis_petitioners.id"],
                                name=op.f("fk_uscis_petitioner_years_petitioner_id_uscis_petitioners"),
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_uscis_petitioner_years")),
        sa.UniqueConstraint("petitioner_id", "fiscal_year", name="uq_uscis_petitioner_years_fy"),
    )


def downgrade() -> None:
    op.drop_table("uscis_petitioner_years")
    op.drop_table("uscis_petitioners")
    with op.batch_alter_table("canonical_companies") as batch:
        batch.drop_column("hq_region")
