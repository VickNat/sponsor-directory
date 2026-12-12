import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _not_serverless() -> bool:
    """Vercel sets VERCEL=1. Serverless functions freeze between requests, so in-process
    schedulers and background threads can't run there."""
    return not os.environ.get("VERCEL")


class Settings(BaseSettings):
    """Runtime configuration. Every field can be overridden with an env var of the same name."""

    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # SQLite by default. For Postgres (e.g. Neon) paste the provider's postgres:// or
    # postgresql:// URL as-is; it is pointed at the psycopg 3 driver automatically.
    database_url: str = f"sqlite:///{BACKEND_DIR / 'data' / 'sponsors.db'}"

    http_user_agent: str = "sponsor-directory/0.1"
    http_timeout_seconds: float = 60.0

    # Health check: a run that fetches fewer rows than this fraction of the last successful run
    # is rejected (protects against truncated downloads marking half the register as removed).
    ingest_min_row_ratio: float = 0.5
    ingest_batch_size: int = 5000
    # A run left in "running" state longer than this is assumed dead (crashed process).
    ingest_stale_after_minutes: int = 30

    # Browser origins allowed to call the API (the Next.js frontend). JSON list in the env var.
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # Scheduler: refresh every source daily, and once on startup unless the data is fresh.
    # Run the API as a single process (one uvicorn worker) so only one scheduler exists.
    # Off by default on Vercel, where a scheduled GitHub Actions job runs ingestion instead.
    scheduler_enabled: bool = Field(default_factory=_not_serverless)
    refresh_hour_utc: int = 6
    refresh_minute_utc: int = 0
    refresh_on_startup: bool = True
    startup_refresh_min_age_hours: float = 12.0
    # POST /refresh runs ingestion in a background thread: impossible on serverless.
    manual_refresh_enabled: bool = Field(default_factory=_not_serverless)
    # If set, POST /refresh requires header "X-Refresh-Token: <value>".
    refresh_token: str | None = None

    # CDN caching for read endpoints (s-maxage). The data changes once a day, so a few minutes of
    # caching costs nothing in freshness and keeps a sleeping serverless database asleep. 0 = off.
    cache_max_age_seconds: int = 300

    # `cli sync` copies this database's curation (review decisions, USCIS data) into this one,
    # e.g. Neon's *direct* connection string. Keep it in backend/.env (git-ignored).
    sync_target_url: str | None = None

    # API access. With FRONTEND_API_KEY set, every endpoint except /health and the docs needs
    # either that key (the website's server sends it as ?_k=) or a personal API key (X-API-Key
    # header, made on the account page), which is rate-limited. Unset: the API is open (local dev).
    frontend_api_key: str | None = None
    api_key_per_minute: int = 60
    api_key_per_day: int = 1000
    api_key_per_day_pro: int = 10_000
    # CSV export rows for personal API keys and free accounts (Pro gets the full 10,000; P6).
    csv_free_rows: int = 500

    # Payments (Dodo Payments, merchant of record). Unset: Pro can't be bought (only granted by hand).
    dodo_env: str = "test"  # test | live: which Dodo host and keys
    dodo_api_key: str | None = None  # dodo_test_... / dodo_live_...
    dodo_webhook_secret: str | None = None  # from Dodo: Developer -> Webhooks
    dodo_product_month: str | None = None  # product id of the 1-month pass
    dodo_product_quarter: str | None = None  # product id of the 3-month pass

    # Alert emails (`cli alerts digest`). Links in emails point at the site. Sending needs a Resend
    # API key and a verified sender on our own domain; without them the digest is a dry run.
    site_url: str = "https://landfall.works"
    resend_api_key: str | None = None
    email_from: str | None = None  # e.g. "Landfall <alerts@example.com>"

    @field_validator("database_url", "sync_target_url")
    @classmethod
    def _use_psycopg3(cls, url: str | None) -> str | None:
        for prefix in ("postgres://", "postgresql://"):
            if url and url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
