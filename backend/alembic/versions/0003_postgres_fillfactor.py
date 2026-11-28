"""postgres: leave free space in companies/licences pages so daily refreshes update in place

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-28

Every refresh rewrites last_seen on every row. With the default fillfactor (100) each update
writes a new row version on another page and new entries in every index (including the large
trigram GIN indexes), so a free-tier database grew ~58 MB per run until vacuumed. With free space
on the page, Postgres does HOT (heap-only) updates: refreshes only change non-indexed columns, so
the new version stays on the same page and indexes are untouched. Applies to pages written after
the change; on an existing large table run VACUUM FULL once to rewrite it. No-op on SQLite.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("companies", "licences")


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table in TABLES:
            op.execute(f"ALTER TABLE {table} SET (fillfactor = 70)")


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table in TABLES:
            op.execute(f"ALTER TABLE {table} RESET (fillfactor)")
