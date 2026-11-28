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


@lru_cache
def get_settings() -> Settings:
    return Settings()
