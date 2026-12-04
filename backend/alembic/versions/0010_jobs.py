"""job_boards + jobs: open roles from companies' public ATS job-board APIs

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "job_boards",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("canonical_companies.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("ats", sa.String(16), nullable=False),
        sa.Column("board", sa.String(128), nullable=False),
        sa.Column("region", sa.String(8), nullable=False, server_default=""),
        sa.Column("last_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_ok_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("jobs_listed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("jobs_kept", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("ats", "board", name="uq_job_boards_ats_board"),
    )
    op.create_index("ix_job_boards_company", "job_boards", ["company_id"])
    op.create_table(
        "jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("board_id", sa.Integer(), sa.ForeignKey("job_boards.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("canonical_companies.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("external_id", sa.String(128), nullable=False),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("department", sa.String(256), nullable=True),
        sa.Column("location", sa.String(1024), nullable=False, server_default=""),
        sa.Column("countries", sa.String(32), nullable=False, server_default=""),
        sa.Column("workplace", sa.String(16), nullable=True),
        sa.Column("url", sa.String(1024), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("salary_min", sa.Integer(), nullable=True),
        sa.Column("salary_max", sa.Integer(), nullable=True),
        sa.Column("salary_currency", sa.String(3), nullable=True),
        sa.Column("salary_interval", sa.String(16), nullable=True),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("board_id", "external_id", name="uq_jobs_board_external"),
    )
    op.create_index("ix_jobs_company", "jobs", ["company_id"])
    op.create_index("ix_jobs_posted", "jobs", ["posted_at"])


def downgrade() -> None:
    op.drop_table("jobs")
    op.drop_table("job_boards")
