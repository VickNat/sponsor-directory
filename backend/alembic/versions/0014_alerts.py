"""job_alerts, watched_companies.seen_at, jobs.first_seen index

A job alert is a saved /jobs search. Roles first seen after the alert's seen_at are "new for you"
(shown in the app, in its private RSS feed, and in email digests once email is switched on);
watched_companies.seen_at does the same for a followed company's roles.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "job_alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("auth_user.id", ondelete="CASCADE"), nullable=False),
        sa.Column("q", sa.String(100), nullable=True),
        sa.Column("country", sa.String(2), nullable=True),
        sa.Column("segment", sa.String(16), nullable=True),
        sa.Column("sponsorship", sa.String(16), nullable=False, server_default="likely"),
        sa.Column("remote", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("relocation", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("email", sa.String(8), nullable=False, server_default="daily"),  # daily | weekly | off
        sa.Column("token", sa.String(64), nullable=False),  # private RSS feed and email unsubscribe
        sa.Column("seen_at", TS, nullable=False),
        sa.Column("emailed_at", TS, nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.UniqueConstraint("token", name="uq_job_alerts_token"),
    )
    op.create_index("ix_job_alerts_user", "job_alerts", ["user_id"])
    with op.batch_alter_table("watched_companies") as b:
        b.add_column(sa.Column("seen_at", TS, nullable=True))
    op.execute("UPDATE watched_companies SET seen_at = created_at")
    op.create_index("ix_jobs_first_seen", "jobs", ["first_seen"])


def downgrade() -> None:
    op.drop_index("ix_jobs_first_seen", table_name="jobs")
    with op.batch_alter_table("watched_companies") as b:
        b.drop_column("seen_at")
    op.drop_index("ix_job_alerts_user", table_name="job_alerts")
    op.drop_table("job_alerts")
