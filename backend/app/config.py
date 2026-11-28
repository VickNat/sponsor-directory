from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime configuration. Every field can be overridden with an env var of the same name."""

    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # SQLite by default; set e.g. postgresql+psycopg://user:pass@host/db for Postgres.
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
    scheduler_enabled: bool = True
    refresh_hour_utc: int = 6
    refresh_minute_utc: int = 0
    refresh_on_startup: bool = True
    startup_refresh_min_age_hours: float = 12.0
    # If set, POST /refresh requires header "X-Refresh-Token: <value>".
    refresh_token: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
