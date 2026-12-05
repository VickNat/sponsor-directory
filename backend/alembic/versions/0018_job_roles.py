"""jobs.role_type / jobs.level (from the title, app/jobs/roles.py) and the same filters on alerts

Existing roles are classified here; the daily refresh keeps them current.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.jobs.roles import classify_role

    with op.batch_alter_table("jobs") as b:
        b.add_column(sa.Column("role_type", sa.String(16), nullable=True))
        b.add_column(sa.Column("level", sa.String(8), nullable=True))
    op.create_index("ix_jobs_role_type", "jobs", ["role_type"])
    op.create_index("ix_jobs_level", "jobs", ["level"])
    with op.batch_alter_table("job_alerts") as b:
        b.add_column(sa.Column("role_type", sa.String(16), nullable=True))
        b.add_column(sa.Column("level", sa.String(8), nullable=True))

    conn = op.get_bind()
    jobs = sa.table("jobs", sa.column("id", sa.Integer), sa.column("title", sa.String), sa.column("department", sa.String),
                    sa.column("role_type", sa.String), sa.column("level", sa.String))
    rows = conn.execute(sa.select(jobs.c.id, jobs.c.title, jobs.c.department)).all()
    groups: dict[tuple[str, str], list[int]] = {}
    for jid, title, dept in rows:
        groups.setdefault(classify_role(title or "", dept), []).append(jid)
    for (rt, lv), ids in groups.items():  # one UPDATE per (type, level) pair, in chunks: few round trips
        for i in range(0, len(ids), 1000):
            conn.execute(jobs.update().where(jobs.c.id.in_(ids[i:i + 1000])).values(role_type=rt, level=lv))


def downgrade() -> None:
    with op.batch_alter_table("job_alerts") as b:
        b.drop_column("level")
        b.drop_column("role_type")
    op.drop_index("ix_jobs_level", table_name="jobs")
    op.drop_index("ix_jobs_role_type", table_name="jobs")
    with op.batch_alter_table("jobs") as b:
        b.drop_column("level")
        b.drop_column("role_type")
