# Sponsor Directory

A searchable, auto-updating directory of companies **licensed to sponsor work visas**. It is a
sponsor directory, not a job board: a listing means the company *can* sponsor, not that it is hiring.

v1 source: the UK Home Office [register of licensed sponsors (workers)](https://www.gov.uk/government/publications/register-of-licensed-sponsors-workers).

```
backend/    FastAPI + SQLAlchemy (SQLite now, Postgres-ready), Alembic migrations
frontend/   Next.js 16 App Router + TypeScript + Tailwind 4
```

## Quick start

Run each in its own terminal:

```bash
cd backend && uv sync && uv run alembic upgrade head && uv run uvicorn app.main:app --port 8000
```

```bash
cd frontend && pnpm install && pnpm dev
```

Then open http://localhost:3000. On first start the API loads the UK register in the background
(1–3 minutes depending on GOV.UK), so the directory fills in once that finishes.

## Deployment (free tiers)

| Piece | Where | Notes |
|---|---|---|
| Frontend | Vercel project, Root Directory `frontend` | env `API_URL` = the API project's URL |
| API | Vercel project, Root Directory `backend` | FastAPI on Vercel's Python runtime; env `DATABASE_URL` = Neon **pooled** connection string |
| Database | Neon Postgres (London, `aws-eu-west-2`) | free plan: 1 GB; production is about 375 MB (220 MB fully vacuumed) |
| Daily refresh | GitHub Actions, `.github/workflows/refresh.yml` | 06:00 UTC plus manual "Run workflow"; repo secret `DATABASE_URL` = Neon **direct** connection string |
| CI | GitHub Actions, `.github/workflows/ci.yml` | backend tests on SQLite and Postgres |

How it behaves on serverless:

- On Vercel (`VERCEL=1`) the in-process scheduler and `POST /refresh` are off. Serverless functions
  freeze between requests, so the GitHub workflow runs migrations and ingestion instead.
- Read endpoints send `Cache-Control: s-maxage=300` (`CACHE_MAX_AGE_SECONDS`), so Vercel's CDN
  answers repeat requests and the database can stay asleep.
- Postgres URLs can be pasted as the provider gives them (`postgres://` or `postgresql://`); they
  are switched to the psycopg 3 driver automatically.
- After each ingestion, Postgres runs `VACUUM (ANALYZE)`, and migration `0003` sets fillfactor 70.
  Together they stop the daily all-row refresh from growing the database towards the free-tier cap.
- Both Vercel projects pin the London region (`lhr1`) in their `vercel.json`, next to the database.
  The frontend's `vercel.json` pins pnpm 12 to match `package.json`.
- GitHub pauses scheduled workflows in public repos after 60 days without repo activity. If the
  data stops updating, re-enable the workflow from the Actions tab.

**Curation is local; `sync` copies it to production.** The daily job rebuilds registers, seeds and
mapping by itself. Review decisions and USCIS data can't be made there: reviews are a person's
call, and USCIS name discovery needs archive files downloaded by hand. After a local review or
USCIS session, copy them over:

```bash
# backend/.env (git-ignored): SYNC_TARGET_URL=<Neon *direct* connection string>
uv run python -m app.cli sync --dry-run   # everything in one transaction, then rolled back
uv run python -m app.cli sync             # copy, then rebuild US signals on the target (a few MB)
# then Actions -> "Refresh register" -> Run workflow, so approved register merges apply now
# rather than at the next daily run (`sync --map` does it from here, but reads ~100 MB)
```

The two databases have different ids, so rows are matched by natural keys: companies by seed key,
register records by (country, name, town), and USCIS filing names by name. The target's decisions
and USCIS rows are replaced by the local ones, so re-running is safe. The target must be migrated
and seeded first; the refresh workflow does both. Over a slow connection the sync takes a few
minutes; re-mapping from afar took long enough to drop the connection, so it runs in the workflow.

## Frontend

Two pages:

- **Directory (`/`):** companies merged across countries, with name search (debounced; also
  matches other names and USCIS filing names), "sponsors in" country toggles (pick several for
  companies that sponsor in all of them), visa route, Tech and S&P 500 toggles, a minimum of US
  new-hire H-1B approvals, and sorting by best match, name or US approvals. Each row shows where
  the company sponsors, its routes and its latest US new hires. The header shows the company count,
  each register's last update and register additions/removals over the past 7 days.
- **Company (`/companies/{id}`):** what each source says per country (routes, rating, locations,
  company numbers, a link to the official register), US H-1B volumes with the names the company
  files under, a chart of new-hire approvals by fiscal year (with the numbers in a table), and the
  register entries merged into the company. Website and careers links show once they are curated.

Filters live in the URL, so any view can be shared or bookmarked. Light and dark themes follow
the OS, and the toggle in the header remembers your choice. The chart is plain server-rendered
HTML (no chart library) in colours validated for both themes.

All data is fetched server-side from the API (`API_URL`, default `http://127.0.0.1:8000`; see
`frontend/.env.example`), so the browser never calls the API directly. The page uses Next 16
Cache Components: the header, banner and footer are prerendered, and the live counts and results
stream in.

```bash
cd frontend
pnpm dev                 # http://localhost:3000
pnpm lint
pnpm build && pnpm start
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

### API

```bash
uv run uvicorn app.main:app --reload      # http://localhost:8000/docs for interactive docs
```

| Endpoint | Purpose |
|---|---|
| `GET /companies` | Directory of companies, merged across countries (v2). Filters: `q` (name substring; also matches aliases, register names and USCIS filing names), `country` (where it can sponsor now; repeat for *all of*), `is_tech`, `list` (`sp500`, `tech`), `min_us_approvals` (US new-employment approvals in `us_year`, default the latest fiscal year), `location` and `visa_route` (through its register records), `status` (`active` default, `inactive`, `all`), `scope` (`all` default; `notable`: the S&P 500 and curated tech companies only), `sort` (`relevance` default: names starting with `q`, then curated-list companies, then name; `name`; `us_approvals`), `page`, `page_size` (max 100). |
| `GET /companies/{id}` | One company: profile, lists and aliases, what each source says per country (routes, ratings, locations, record counts), US volumes per fiscal year with its filing names, and its register records. `404` if unknown. |
| `GET /companies/{id}/trend[?by=petitioner]` | US H-1B decisions per fiscal year for charting; `by=petitioner` splits each year by filing name. Empty `years` when there is no US data. |
| `GET /stats` | Company and licence counts by status and country, plus active companies per visa route (also used for the route filter). Cached until the next successful ingestion. |
| `GET /changes?since=YYYY-MM-DD` | Register records added (incl. re-added) and removed since a date (default: last 7 days); each carries `canonical_id` for `GET /companies/{id}`. `entity=licence` shows routes added to or dropped from records that stayed listed. |
| `GET /sources` | Each register with when it was published and last checked. Public and CDN-cached (the frontend's freshness line uses it). |
| `GET /health/ingestion` | Latest run and latest successful run per source. |
| `GET /health` | Liveness check. |
| `POST /refresh[?source=uk]` | Start a refresh in the background (`202`). Returns `409` if one is already running, and `401` without the right `X-Refresh-Token` when `REFRESH_TOKEN` is set. |

Search is index-backed: SQLite uses an FTS5 trigram table kept in sync by triggers, and Postgres
uses `pg_trgm` GIN indexes (migration `0002`). Both give case-insensitive substring matching.
Company search reuses the register index through each company's linked records; the ~600 seed
companies' own names, aliases and filing names are a small plain scan. "Can sponsor now" is stored
on the company (`canonical_companies.sponsor_countries`, migration `0007`) and refreshed whenever
signals are rebuilt, so the default listing never scans the signals table.

Measured on the full data (139,924 companies) with p95 response times: most `GET /companies`
queries take 3–50 ms on SQLite and 4–65 ms on Postgres 17, and detail and trend take 2–4 ms. The
slow ones are searches and filters matching tens of thousands of companies, where counting the
matches dominates: `q=ltd` (57k matches) takes 84 ms on SQLite and 152 ms on Postgres, 2-letter
queries 54 / 74 ms, and `visa_route=Skilled Worker` (120k) 111 / 82 ms. In production the CDN
cache absorbs repeats.

CORS allows `http://localhost:3000` by default (`CORS_ORIGINS` env var, JSON list).

### Scheduler

The API process runs APScheduler. It refreshes every source daily at 06:00 UTC
(`REFRESH_HOUR_UTC` / `REFRESH_MINUTE_UTC`), and once at startup unless the last successful run is
under 12 hours old (`STARTUP_REFRESH_MIN_AGE_HOURS`). Refreshes run in the background and never
overlap. `GET /health/ingestion` shows the next scheduled refresh.

If the server stops mid-refresh, the run is marked `failed` ("interrupted"), and the same happens
on Ctrl+C in the CLI. Set `SCHEDULER_ENABLED=false` to turn the scheduler off. Run the API as a
**single process** (one uvicorn worker): each process would start its own scheduler.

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

### Company entities (v2)

v2 turns the directory company-centric. A **canonical company** gathers sponsorship signals from
every source, so "Google LLC", "Google UK Ltd" and "Google Netherlands B.V." become one entity.

```bash
uv run python -m app.cli seed               # S&P 500 + curated tech list -> canonical companies
uv run python -m app.cli resolve "Google Netherlands B.V." "Apple Europe Limited"
uv run python -m app.cli match-preview uk   # dry run: how seed companies match the UK register
uv run python -m app.cli ingest nl          # Netherlands IND recognised sponsors (work + research)
uv run python -m app.cli ingest dk          # Denmark SIRI fast-track certified companies
uv run python -m app.cli map                # link every register record to a canonical company
uv run python -m app.cli refresh-all        # all of the above in one go (what the daily job runs)
uv run python -m app.cli uscis discover --file ~/Downloads/h1b_datahubexport-20{19,20,21,22,23}.csv
uv run python -m app.cli uscis probe --years 2024-2026   # respelled names via Tax IDs (no archive)
uv run python -m app.cli uscis fetch --years 2019-2026   # per (filing name, year); resumable
uv run python -m app.cli uscis signals      # US volumes -> signals (company x fiscal year)
uv run python -m app.cli review export pending.csv   # fill 'decision' (approve/reject)...
uv run python -m app.cli review import pending.csv   # ...then import; decisions persist
```

- **Seeds** (`backend/app/seeds/`): the S&P 500 (public domain, an open stand-in for the Fortune
  500) plus a curated tech list (`tech_companies.csv`). Duplicates across the two lists are merged
  through shared names or aliases.
- **Matching** (`backend/app/entities/`): names are reduced to a key. The key strips legal forms
  for many countries, country words and structural words ("Group", "Holdings"), while keeping
  "Bank *of America*" intact. A match then lands in one of two tiers:
  - **Automatic:** multi-word keys, and distinctive single-word names from the curated tech list
    ("Google").
  - **Review queue:** everything uncertain. That covers ambiguous names (Apple, Arm, Wise), S&P
    names that shrink to a common word (Dover, Carrier), "brand + more words" subsidiaries
    ("Amazon UK Services") and near-identical spellings.
- **Tables:** `canonical_companies`, `company_aliases`, `company_lists`, `company_source_links`,
  `sponsorship_signals` and `match_candidates`. These sit alongside the register tables, which
  keep their change detection and daily snapshots.
- **Mapping** (`app/entities/mapping.py`): every register record is linked to one canonical
  company.
  - **Seed company:** if there is an approved review decision or exactly one automatic match.
  - **Singleton company:** otherwise. All records with the same name in the same country share
    one, so an employer licensed at several sites is one company. Uncertain candidates are
    queued for review.
  - **Re-running is safe:** company ids stay stable, approvals move records onto the seed
    company, and empty singletons are deleted.
  - **Signals:** one per (company, register), rebuilt each run. Each carries current status,
    routes, ratings, locations and company numbers.
- **More registers:**
  - **Netherlands (IND):** the Work and Research registers of recognised sponsors. Recognition is
    mandatory for highly skilled migrants. Reuse is allowed with attribution.
  - **Denmark (SIRI):** companies certified for the Fast-track scheme. This is a *subset* of
    Danish sponsors, labelled "Fast-track certified".
  - **Identity:** neither register gives a town, so their company number (KvK / CVR) is part of
    each record's identity.
- **US volumes** (`app/us/uscis.py`): H-1B decisions from the USCIS H-1B Employer Data Hub, pulled
  **per company, per fiscal year**. Nothing current is bulk-downloaded. The hub can only be
  filtered by exact filing name, so it works in two steps:
  1. **Discover names.** Match the hub's archived yearly exports (FY2019–2023, 2–5 MB each)
     against our companies. uscis.gov blocks scripted downloads (Akamai), so these files are
     downloaded by hand in a browser.
     - An automatic match is accepted.
     - An ambiguous exact match is also accepted when the filing state equals the company's
       headquarters state.
     - A doubtful match is accepted when it was filed under one of the company's own Tax IDs from
       a state the company files from (`taxid+state`), which catches abbreviations and typos
       ("COGNIZANT TECH SOLUTIONS US CORP", "TATA CONCULTANCY SVCS LTD").
     - Everything else goes to review.
     - A company often has several filing names (Amazon has 5) and spellings drift by year.
       Filing abbreviations are normalised ("SVCS" becomes "services") so they all meet.
  1b. **Probe Tax IDs.** Archive rows carry a Tax ID (last 4 digits of the employer's tax number,
     stored in `uscis_tax_ids`). It survives respellings, and the hub can be filtered by it, so for
     years with no archive (FY2024 on) one small query per (Tax ID, year) lists every name filed
     under it. Four digits are shared by unrelated employers, so a name is only accepted if it
     resolves to the same company (automatic match, or any match from a state it files from).
  2. **Fetch counts.** One query per (name, year), each capped at 2 MB and checked to be for the
     requested name and year, so a silently ignored filter can't become a bulk download.
     Resumable. Commas in names are escaped (`\,`): the hub splits filter values on commas, so
     "PAYPAL, INC." would otherwise match nothing.
  - The DOL salary data (LCA) is **not** used in v2: it is bulk-only, and dol.gov blocks
    automated clients.
- **API** (`app/api/companies.py`): `GET /companies` now lists canonical companies rather than
  register records, and `GET /companies/{id}` and `/companies/{id}/trend` give the per-company
  view (see the API table above). A US presence means at least one approval in the fetched years
  (FY2019–FY2026). Website and careers links are empty until they are curated.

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
