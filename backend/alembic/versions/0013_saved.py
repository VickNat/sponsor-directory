"""saved_jobs / watched_companies / hidden_jobs: what a signed-in user keeps

saved_jobs keeps a snapshot of the role (title, company, location, link, what it said about
sponsorship) because roles disappear from the jobs table once filled; job_id then becomes NULL and
the tracker shows the role as closed, with the user's status and notes intact.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "saved_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("auth_user.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("canonical_companies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("company_name", sa.String(512), nullable=False),
        sa.Column("location", sa.String(1024), nullable=False, server_default=""),
        sa.Column("countries", sa.String(32), nullable=False, server_default=""),
        sa.Column("url", sa.String(1024), nullable=False),
        sa.Column("sponsorship", sa.String(16), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="saved"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("applied_at", TS, nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.UniqueConstraint("user_id", "job_id", name="uq_saved_jobs_user_job"),
    )
    op.create_index("ix_saved_jobs_user", "saved_jobs", ["user_id", "updated_at"])
    op.create_table(
        "watched_companies",
        sa.Column("user_id", sa.String(64), sa.ForeignKey("auth_user.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("canonical_companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.PrimaryKeyConstraint("user_id", "company_id", name="pk_watched_companies"),
    )
    op.create_table(
        "hidden_jobs",
        sa.Column("user_id", sa.String(64), sa.ForeignKey("auth_user.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.PrimaryKeyConstraint("user_id", "job_id", name="pk_hidden_jobs"),
    )


def downgrade() -> None:
    op.drop_table("hidden_jobs")
    op.drop_table("watched_companies")
    op.drop_table("saved_jobs")
