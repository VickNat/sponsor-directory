import os

# Before any app import: tests must never start the real scheduler or touch backend/data/.
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["DATABASE_URL"] = "sqlite://"
# The API's access gate is off unless a test turns it on (backend/.env may set a key locally).
os.environ["FRONTEND_API_KEY"] = ""

from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.sources.base import RegisterSource  # noqa: E402

BACKEND = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def uk_sample_bytes() -> bytes:
    return (FIXTURES / "uk_register_sample.csv").read_bytes()


@pytest.fixture
def isolated_registry():
    """Let a test define throwaway RegisterSource subclasses without leaking them."""
    saved = dict(RegisterSource._registry)
    yield
    RegisterSource._registry.clear()
    RegisterSource._registry.update(saved)


@pytest.fixture
def migrated_engine(tmp_path):
    """A fresh database built by the real Alembic migrations.

    SQLite file per test by default. Set TEST_POSTGRES_URL (e.g.
    postgresql+psycopg://localhost:55432/sponsors_test) to run the same tests on Postgres; the
    public schema of that database is wiped before each test.
    """
    url = os.environ.get("TEST_POSTGRES_URL") or f"sqlite:///{tmp_path / 'test.db'}"
    if url.startswith("postgresql"):
        reset = create_engine(url)
        with reset.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
        reset.dispose()
    engine = migrate(url)
    yield engine
    engine.dispose()


def migrate(url: str):
    """Run the real Alembic migrations on `url` and return an engine for it."""
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    return create_engine(url)


@pytest.fixture
def session_factory(migrated_engine):
    return sessionmaker(bind=migrated_engine, expire_on_commit=False)
