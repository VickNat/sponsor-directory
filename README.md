# Sponsor Directory

A searchable, auto-updating directory of companies **licensed to sponsor work visas**. It is a
sponsor directory, not a job board: a listing means the company *can* sponsor, not that it is hiring.

v1 source: the UK Home Office [register of licensed sponsors (workers)](https://www.gov.uk/government/publications/register-of-licensed-sponsors-workers).

```
backend/    FastAPI + SQLAlchemy (SQLite now, Postgres-ready), Alembic migrations
frontend/   Next.js App Router + TypeScript (checkpoint 5)
```

## Backend

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
cd backend
uv sync                                  # install deps
uv run alembic upgrade head              # create/upgrade the database (backend/data/sponsors.db)
uv run pytest                            # tests (no network)
uv run python -m app.cli sources         # list registered sources
uv run python -m app.cli fetch uk        # fetch + parse the live register, print only (no DB writes)
uv run python -m app.cli ingest uk       # fetch + store with change detection
uv run python -m app.cli runs            # recent ingestion runs
```

`fetch` and `ingest` accept `--file path.csv` to use a local copy of the register, which is handy
for replaying or hand-editing a snapshot. `ingest --force` skips the row-drop health check.

Set `DATABASE_URL` to use another database, e.g. `postgresql+psycopg://user:pass@host/db`
(`psycopg` is installed as a dev dependency). To run the test suite against Postgres:

```bash
TEST_POSTGRES_URL=postgresql+psycopg://user@localhost:5432/sponsors_test uv run pytest
```

That wipes the `public` schema of the given database before each test, so point it at a
throwaway database.

### Ingestion

Each run streams the source into one transaction, stamped with the run's timestamp:

- **New** company or licence: `first_seen` is set. **Present**: `last_seen` is bumped.
  **Missing**: marked `removed` with `removed_at`, never deleted. **Back again**: re-activated and
  logged as `readded`.
- **Health check, before anything is marked removed:** the run fails if the source errors, returns
  0 rows, or returns fewer than 50% of the last successful run's rows (`INGEST_MIN_ROW_RATIO`).
  A failed run rolls back completely and is recorded in `ingestion_runs` with the reason.
- The first successful run of a source is a **baseline**. It records its counts but writes no
  `change_events`.
- One ingestion runs at a time. A run left `running` for over 30 minutes is treated as crashed.

### Data model

- `companies`: one organisation at one location in one country. Identity is
  `(country, name_key, city_key)`, where keys are casefolded with whitespace collapsed.
- `licences`: one row per company per visa route, with tier and rating.
- `ingestion_runs`: one row per fetch attempt, with counts, status and the error if it failed.
- `change_events`: append-only log of additions, removals and re-additions, used by `GET /changes`.

Companies and licences are never deleted. When they leave the register they are marked `removed`.

### Adding a country

Add one module in `backend/app/sources/` containing a `RegisterSource` subclass that sets `key`,
`country`, `display_name` and `homepage_url` and implements `fetch()` to yield `SponsorRecord`s.
The module is discovered automatically. See `app/sources/uk.py`.
