from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


def make_engine(url: str | None = None) -> Engine:
    url = url or get_settings().database_url
    is_sqlite = url.startswith("sqlite")
    if is_sqlite:
        # SQLite connections are used from the scheduler thread as well as request threads.
        engine = create_engine(url, connect_args={"check_same_thread": False})
    else:
        engine = create_engine(
            url,
            # Serverless Postgres (Neon) drops idle connections when its compute sleeps:
            # check each pooled connection before use and recycle old ones.
            pool_pre_ping=True,
            pool_recycle=300,
        )
    if is_sqlite:

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _record):  # pragma: no cover - trivial
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")  # readers don't block the ingestion writer
            cur.execute("PRAGMA synchronous=NORMAL")
            cur.close()

    return engine


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def vacuum(tables: list[str], bind: Engine | None = None) -> None:
    """Postgres: VACUUM (ANALYZE) the given tables so daily full rewrites (register refresh,
    signal rebuild) don't grow the database. Must run outside a transaction. No-op elsewhere."""
    from sqlalchemy import text

    bind = bind or engine
    if bind.dialect.name != "postgresql":
        return
    with bind.connect() as conn:
        conn = conn.execution_options(isolation_level="AUTOCOMMIT")
        conn.execute(text(f"VACUUM (ANALYZE) {', '.join(tables)}"))
