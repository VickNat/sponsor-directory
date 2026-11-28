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
```

Set `DATABASE_URL` to use another database, e.g. `postgresql+psycopg://user:pass@host/db`
(install a Postgres driver first).

### Data model

- `companies`: one organisation at one location in one country. Identity is
  `(country, name_key, city_key)`, where keys are casefolded with whitespace collapsed.
- `licences`: one row per company per visa route, with tier and rating.
- `ingestion_runs`: one row per fetch attempt (checkpoint 2).
- `change_events`: append-only log of additions and removals, used by `GET /changes` (checkpoint 2).

Companies and licences are never deleted. When they leave the register they are marked `removed`.

### Adding a country

Add one module in `backend/app/sources/` containing a `RegisterSource` subclass that sets `key`,
`country`, `display_name` and `homepage_url` and implements `fetch()` to yield `SponsorRecord`s.
The module is discovered automatically. See `app/sources/uk.py`.
