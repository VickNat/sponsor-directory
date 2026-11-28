"""search indexes: FTS5 trigram table on SQLite, pg_trgm GIN indexes on Postgres; name sort index;
covering route index

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQLITE_UP = [
    """CREATE VIRTUAL TABLE companies_fts USING fts5(
        name, city, region, content='companies', content_rowid='id', tokenize='trigram'
    )""",
    """CREATE TRIGGER companies_fts_ai AFTER INSERT ON companies BEGIN
        INSERT INTO companies_fts(rowid, name, city, region)
        VALUES (new.id, new.name, new.city, new.region);
    END""",
    """CREATE TRIGGER companies_fts_ad AFTER DELETE ON companies BEGIN
        INSERT INTO companies_fts(companies_fts, rowid, name, city, region)
        VALUES ('delete', old.id, old.name, old.city, old.region);
    END""",
    # Ingestion touches every row each run; only re-index rows whose searchable text changed.
    """CREATE TRIGGER companies_fts_au AFTER UPDATE OF name, city, region ON companies
    WHEN old.name IS NOT new.name OR old.city IS NOT new.city OR old.region IS NOT new.region
    BEGIN
        INSERT INTO companies_fts(companies_fts, rowid, name, city, region)
        VALUES ('delete', old.id, old.name, old.city, old.region);
        INSERT INTO companies_fts(rowid, name, city, region)
        VALUES (new.id, new.name, new.city, new.region);
    END""",
    "INSERT INTO companies_fts(companies_fts) VALUES ('rebuild')",
]

SQLITE_DOWN = [
    "DROP TRIGGER IF EXISTS companies_fts_au",
    "DROP TRIGGER IF EXISTS companies_fts_ad",
    "DROP TRIGGER IF EXISTS companies_fts_ai",
    "DROP TABLE IF EXISTS companies_fts",
]

POSTGRES_UP = [
    "CREATE EXTENSION IF NOT EXISTS pg_trgm",
    "CREATE INDEX ix_companies_name_trgm ON companies USING gin (name gin_trgm_ops)",
    "CREATE INDEX ix_companies_city_trgm ON companies USING gin (city gin_trgm_ops)",
    "CREATE INDEX ix_companies_region_trgm ON companies USING gin (region gin_trgm_ops)",
]

POSTGRES_DOWN = [
    "DROP INDEX IF EXISTS ix_companies_region_trgm",
    "DROP INDEX IF EXISTS ix_companies_city_trgm",
    "DROP INDEX IF EXISTS ix_companies_name_trgm",
]


def upgrade() -> None:
    op.create_index("ix_companies_status_name", "companies", ["status", "name_key"])
    op.drop_index("ix_licences_route_status", "licences")
    op.create_index("ix_licences_route_status", "licences", ["visa_route", "status", "company_id"])
    dialect = op.get_bind().dialect.name
    for stmt in {"sqlite": SQLITE_UP, "postgresql": POSTGRES_UP}.get(dialect, []):
        op.execute(stmt)


def downgrade() -> None:
    dialect = op.get_bind().dialect.name
    for stmt in {"sqlite": SQLITE_DOWN, "postgresql": POSTGRES_DOWN}.get(dialect, []):
        op.execute(stmt)
    op.drop_index("ix_licences_route_status", "licences")
    op.create_index("ix_licences_route_status", "licences", ["visa_route", "status"])
    op.drop_index("ix_companies_status_name", "companies")
