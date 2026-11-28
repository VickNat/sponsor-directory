"""initial schema: companies, licences, ingestion_runs, change_events

Revision ID: 0001
Revises:
Create Date: 2026-11-28

Uses plain sa.DateTime(timezone=True) for timestamp columns; app.models.UTCDateTime only changes
Python-side conversion, so migrations stay independent of application code.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ts(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=16)


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("country", sa.String(length=2), nullable=False),
        sa.Column("name", sa.String(length=512), nullable=False),
        sa.Column("city", sa.String(length=256), nullable=True),
        sa.Column("region", sa.String(length=256), nullable=True),
        sa.Column("source_url", sa.String(length=1024), nullable=False),
        _ts("first_seen"),
        _ts("last_seen"),
        _ts("removed_at", nullable=True),
        sa.Column("status", _enum("company_status", "active", "removed"), nullable=False),
        sa.Column("name_key", sa.String(length=512), nullable=False),
        sa.Column("city_key", sa.String(length=256), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_companies")),
        sa.UniqueConstraint("country", "name_key", "city_key", name="uq_companies_identity"),
    )
    op.create_index("ix_companies_country_status", "companies", ["country", "status"])
    op.create_index("ix_companies_first_seen", "companies", ["first_seen"])
    op.create_index("ix_companies_removed_at", "companies", ["removed_at"])
    op.create_index("ix_companies_source_status", "companies", ["source", "status"])

    op.create_table(
        "ingestion_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        _ts("started_at"),
        _ts("finished_at", nullable=True),
        sa.Column("status", _enum("run_status", "running", "success", "failed"), nullable=False),
        sa.Column("rows_fetched", sa.Integer(), nullable=False),
        sa.Column("added", sa.Integer(), nullable=False),
        sa.Column("removed", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("source_file_url", sa.String(length=1024), nullable=True),
        _ts("source_published_at", nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ingestion_runs")),
    )
    op.create_index("ix_ingestion_runs_source_started", "ingestion_runs", ["source", "started_at"])

    op.create_table(
        "licences",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("visa_route", sa.String(length=128), nullable=False),
        sa.Column("tier", sa.String(length=64), nullable=True),
        sa.Column("rating", sa.String(length=64), nullable=True),
        _ts("first_seen"),
        _ts("last_seen"),
        _ts("removed_at", nullable=True),
        sa.Column("status", _enum("licence_status", "active", "removed"), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_licences_company_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_licences")),
        sa.UniqueConstraint("company_id", "visa_route", name="uq_licences_company_route"),
    )
    op.create_index("ix_licences_route_status", "licences", ["visa_route", "status"])

    op.create_table(
        "change_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("entity", _enum("change_entity", "company", "licence"), nullable=False),
        sa.Column("kind", _enum("change_kind", "added", "removed", "readded"), nullable=False),
        sa.Column("visa_route", sa.String(length=128), nullable=True),
        _ts("occurred_at"),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_change_events_company_id_companies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["ingestion_runs.id"], name=op.f("fk_change_events_run_id_ingestion_runs")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_change_events")),
    )
    op.create_index("ix_change_events_company", "change_events", ["company_id"])
    op.create_index("ix_change_events_occurred_entity", "change_events", ["occurred_at", "entity"])


def downgrade() -> None:
    op.drop_table("change_events")
    op.drop_table("licences")
    op.drop_table("ingestion_runs")
    op.drop_table("companies")
