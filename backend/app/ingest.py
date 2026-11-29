"""Ingestion: stream a source into the database with change detection.

One run, step by step:

1. Guard: only one ingestion at a time. A leftover ``running`` row older than
   ``ingest_stale_after_minutes`` is marked failed (its process died); a recent one blocks the run.
2. An ``ingestion_runs`` row is committed as ``running`` so failures are always visible.
3. Every record is upserted in batches inside ONE data transaction, stamped with the run's
   timestamp ``ts``. New companies/licences get ``first_seen = ts``; all present rows get
   ``last_seen = ts``.
4. Health check, before anything is marked removed: the run fails if the source raised, returned
   0 rows, or returned fewer than ``ingest_min_row_ratio`` x the last successful run's rows.
   Failing rolls back the whole data transaction, so stored data is exactly as before.
5. Change detection is set-based SQL over the stamps:
   - present now but ``status = removed``  → re-added
   - ``first_seen = ts``                     → added
   - ``status = active`` but ``last_seen < ts`` → removed (soft: status + removed_at, never deleted)
   Each change is appended to ``change_events``. The first successful run of a source is the
   *baseline*: it records counts on the run but writes no events, so "added this week" doesn't
   open at 127k.
6. Commit, then mark the run ``success`` with its counts.

Licence-level events are only written for companies that existed before this run and are still
present (a route added to / dropped from a known company). A wholly new or removed company gets
one company event rather than one per route.

Assumes one process runs ingestion at a time (single API worker + scheduler, or the CLI).
"""

import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import and_, case, func, literal, select, text, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.sql.expression import Insert

from app.config import get_settings
from app.db import SessionLocal
from app.models import (
    ChangeEntity,
    ChangeEvent,
    Company,
    IngestionRun,
    Licence,
    RunStatus,
    Status,
    UTCDateTime,
    utcnow,
)
from app.normalize import key
from app.sources import RegisterSource, SponsorRecord, get_source

log = logging.getLogger(__name__)

C = Company.__table__.c
L = Licence.__table__.c
E = ChangeEvent.__table__

# One ingestion at a time, across sources: SQLite allows a single writer, and runs are short.
_lock = threading.Lock()
# The run this process is executing, if any (lets a shutting-down server close it out).
_active_run_id: int | None = None


class IngestionInProgress(RuntimeError):
    pass


class HealthCheckFailed(RuntimeError):
    pass


@dataclass
class RunCounts:
    rows: int = 0
    companies: dict[str, int] = field(default_factory=dict)  # added / readded / removed
    licences: dict[str, int] = field(default_factory=dict)


def ingest(
    source: RegisterSource | str,
    *,
    session_factory: sessionmaker[Session] | None = None,
    now: datetime | None = None,
    force: bool = False,
    min_row_ratio: float | None = None,
    batch_size: int | None = None,
) -> IngestionRun:
    """Run one ingestion and return its ``IngestionRun`` (status ``success`` or ``failed``).

    Failures are recorded on the run rather than raised. Raises ``IngestionInProgress`` if another
    ingestion is running. ``force`` skips the row-ratio check (never the zero-row check), for when
    a register genuinely shrinks a lot.
    """
    settings = get_settings()
    owns_source = isinstance(source, str)
    src = get_source(source)() if isinstance(source, str) else source
    factory = session_factory or SessionLocal
    ratio = settings.ingest_min_row_ratio if min_row_ratio is None else min_row_ratio
    batch = batch_size or settings.ingest_batch_size

    if not _lock.acquire(blocking=False):
        raise IngestionInProgress("an ingestion is already running in this process")
    try:
        return _run(src, factory, now or utcnow(), force, ratio, batch)
    finally:
        _lock.release()
        if owns_source:
            src.close()


def _run(
    src: RegisterSource,
    factory: sessionmaker[Session],
    ts: datetime,
    force: bool,
    ratio: float,
    batch_size: int,
) -> IngestionRun:
    global _active_run_id
    run_id, prev_rows = _start_run(factory, src.key, ts)
    _active_run_id = run_id
    baseline = prev_rows is None
    counts = RunCounts()
    started = time.perf_counter()
    log.info("ingest %s: run %d started%s", src.key, run_id, " (baseline)" if baseline else "")

    data = factory()
    try:
        _load(data, src, ts, batch_size, counts)
        _health_check(counts.rows, prev_rows, ratio, force)
        _detect_changes(data, src.key, run_id, ts, baseline, counts)
        data.commit()
    except Exception as exc:
        data.rollback()
        log.error("ingest %s: run %d failed, data unchanged: %s", src.key, run_id, exc)
        return _finish_run(factory, run_id, src, counts, error=f"{type(exc).__name__}: {exc}")
    except BaseException as exc:  # Ctrl+C / SystemExit: record it, then let it propagate
        data.rollback()
        _finish_run(factory, run_id, src, counts, error=f"interrupted: {type(exc).__name__}")
        raise
    finally:
        data.close()
        _active_run_id = None

    _post_commit_maintenance(factory)
    run = _finish_run(factory, run_id, src, counts)
    log.info(
        "ingest %s: run %d ok in %.1fs: %d rows; companies %s; licences %s",
        src.key, run_id, time.perf_counter() - started, counts.rows, counts.companies, counts.licences,
    )
    return run


# -- run bookkeeping -----------------------------------------------------------------------------


def mark_active_run_interrupted(factory: sessionmaker[Session], reason: str) -> int | None:
    """Close out this process's in-flight run as failed (e.g. the API is shutting down).

    The run's data transaction dies with the process and rolls back, so marking it failed is
    accurate, and it stops the leftover ``running`` row from blocking refreshes until it goes stale.
    """
    run_id = _active_run_id
    if run_id is None:
        return None
    with factory() as s:
        s.execute(
            update(IngestionRun)
            .where(IngestionRun.id == run_id, IngestionRun.status == RunStatus.running)
            .values(status=RunStatus.failed, finished_at=utcnow(), error=reason)
        )
        s.commit()
    log.warning("run %d marked failed: %s", run_id, reason)
    return run_id


def _start_run(factory: sessionmaker[Session], source_key: str, ts: datetime) -> tuple[int, int | None]:
    """Create the ``running`` row. Returns (run id, rows of last successful run or None)."""
    stale_before = ts - timedelta(minutes=get_settings().ingest_stale_after_minutes)
    with factory() as s:
        running = s.scalars(select(IngestionRun).where(IngestionRun.status == RunStatus.running)).all()
        for r in running:
            if r.started_at > stale_before:
                raise IngestionInProgress(
                    f"run {r.id} ({r.source}) started at {r.started_at:%Y-%m-%d %H:%M} UTC is still running"
                )
            r.status = RunStatus.failed
            r.finished_at = ts
            r.error = "interrupted: the process stopped before the run finished"

        prev_rows = s.scalar(
            select(IngestionRun.rows_fetched)
            .where(IngestionRun.source == source_key, IngestionRun.status == RunStatus.success)
            .order_by(IngestionRun.started_at.desc())
            .limit(1)
        )
        run = IngestionRun(
            source=source_key, started_at=ts, status=RunStatus.running, rows_fetched=0, added=0, removed=0
        )
        s.add(run)
        s.commit()
        return run.id, prev_rows


def _finish_run(
    factory: sessionmaker[Session],
    run_id: int,
    src: RegisterSource,
    counts: RunCounts,
    error: str | None = None,
) -> IngestionRun:
    with factory() as s:
        run = s.get_one(IngestionRun, run_id)
        run.finished_at = utcnow()
        run.rows_fetched = counts.rows
        run.status = RunStatus.failed if error else RunStatus.success
        run.error = error[:4000] if error else None
        if not error:
            run.added = counts.companies.get("added", 0) + counts.companies.get("readded", 0)
            run.removed = counts.companies.get("removed", 0)
        if src.snapshot is not None:
            run.source_file_url = src.snapshot.file_url
            run.source_published_at = src.snapshot.published_at
        s.commit()
        s.refresh(run)
        s.expunge(run)
        return run


def _post_commit_maintenance(factory: sessionmaker[Session]) -> None:
    """Housekeeping after a committed run. Never fails the run: the data is already in.

    Postgres: every refresh rewrites last_seen on every row, leaving ~one dead version per row.
    VACUUM makes that space reusable straight away, while the compute is awake (a scale-to-zero
    database like Neon may sleep before autovacuum gets to it), so the database stays its size
    instead of growing daily towards a free-tier storage cap. SQLite: refresh planner stats.
    """
    with factory() as s:
        bind = s.get_bind()
    try:
        with bind.connect() as conn:
            if bind.dialect.name == "postgresql":
                conn = conn.execution_options(isolation_level="AUTOCOMMIT")  # VACUUM can't run in a tx
                conn.execute(text("VACUUM (ANALYZE) companies, licences"))
            elif bind.dialect.name == "sqlite":
                conn.execute(text("PRAGMA optimize"))
    except Exception:
        log.warning("post-ingest maintenance failed (data is committed)", exc_info=True)


def _health_check(rows: int, prev_rows: int | None, ratio: float, force: bool) -> None:
    if rows == 0:
        raise HealthCheckFailed("source returned 0 rows")
    if prev_rows and not force and rows < prev_rows * ratio:
        raise HealthCheckFailed(
            f"source returned {rows:,} rows, under {ratio:.0%} of the last successful run "
            f"({prev_rows:,}); re-run with force if the drop is genuine"
        )


# -- loading -------------------------------------------------------------------------------------


def _insert(session: Session, table) -> Insert:
    """Dialect-specific INSERT that supports ON CONFLICT DO UPDATE."""
    dialect = session.get_bind().dialect.name
    if dialect == "sqlite":
        return sqlite.insert(table)
    if dialect == "postgresql":
        return postgresql.insert(table)
    raise NotImplementedError(f"upsert not implemented for {dialect}")


def _load(s: Session, src: RegisterSource, ts: datetime, batch_size: int, counts: RunCounts) -> None:
    batch: list[SponsorRecord] = []
    for rec in src.fetch():
        counts.rows += 1
        batch.append(rec)
        if len(batch) >= batch_size:
            _upsert_batch(s, src.key, batch, ts)
            batch.clear()
    if batch:
        _upsert_batch(s, src.key, batch, ts)


def _upsert_batch(s: Session, source_key: str, records: list[SponsorRecord], ts: datetime) -> None:
    # Merge duplicates inside the batch first: Postgres rejects an INSERT ... ON CONFLICT that
    # touches the same row twice. First spelling wins; a missing county is filled from a later row.
    companies: dict[tuple[str, str, str], dict] = {}
    licences: dict[tuple[tuple[str, str, str], str], dict] = {}
    for r in records:
        place_key = key(r.city) or (f"#{r.registration_id}" if r.registration_id else "")
        ck = (r.country, key(r.name), place_key)
        row = companies.get(ck)
        if row is None:
            companies[ck] = {
                "source": source_key, "country": r.country, "name": r.name, "name_key": ck[1],
                "city": r.city, "city_key": ck[2], "region": r.region,
                "registration_id": r.registration_id, "source_url": r.source_url,
                "first_seen": ts, "last_seen": ts, "status": Status.active,
            }
        elif row["region"] is None and r.region:
            row["region"] = r.region
        licences[(ck, r.visa_route)] = {"tier": r.tier, "rating": r.rating}

    # Companies. The same rule applies across batches: if the row was already stamped by this run
    # (a duplicate in an earlier batch) keep its display values; otherwise take the source's
    # latest spelling. first_seen and status are never touched here.
    t = Company.__table__
    stmt = _insert(s, t)
    ex = stmt.excluded
    seen_this_run = C.last_seen == ex.last_seen
    stmt = stmt.on_conflict_do_update(
        index_elements=[C.country, C.name_key, C.city_key],
        set_={
            "name": case((seen_this_run, C.name), else_=ex.name),
            "city": case((seen_this_run, C.city), else_=ex.city),
            "region": case((seen_this_run, func.coalesce(C.region, ex.region)), else_=ex.region),
            "registration_id": ex.registration_id,
            "source_url": ex.source_url,
            "last_seen": ex.last_seen,
        },
    ).returning(C.id, C.country, C.name_key, C.city_key)
    result = s.execute(stmt, list(companies.values()))
    id_by_key = {(r.country, r.name_key, r.city_key): r.id for r in result}

    lt = Licence.__table__
    lstmt = _insert(s, lt)
    lstmt = lstmt.on_conflict_do_update(
        index_elements=[L.company_id, L.visa_route],
        set_={
            "tier": lstmt.excluded.tier,
            "rating": lstmt.excluded.rating,
            "last_seen": lstmt.excluded.last_seen,
        },
    )
    s.execute(
        lstmt,
        [
            {
                "company_id": id_by_key[ck], "visa_route": route, "tier": v["tier"],
                "rating": v["rating"], "first_seen": ts, "last_seen": ts, "status": Status.active,
            }
            for (ck, route), v in licences.items()
        ],
    )


# -- change detection ----------------------------------------------------------------------------


def _detect_changes(
    s: Session, source_key: str, run_id: int, ts: datetime, baseline: bool, counts: RunCounts
) -> None:
    ts_lit = literal(ts, UTCDateTime())
    in_source = C.source == source_key
    source_company_ids = select(C.id).where(in_source)

    def count(table, cond) -> int:
        return s.scalar(select(func.count()).select_from(table).where(cond)) or 0

    def log_events(entity: ChangeEntity, kind: str, cond, company_col, route_col) -> None:
        if baseline:
            return
        sel = select(
            literal(run_id), company_col, route_col, literal(entity.value), literal(kind), ts_lit
        ).where(cond)
        s.execute(
            E.insert().from_select(
                ["run_id", "company_id", "visa_route", "entity", "kind", "occurred_at"], sel
            )
        )

    # Licences first: the event filter below needs company statuses as they were before this run.
    lt = Licence.__table__
    lic_in_source = L.company_id.in_(source_company_ids)
    # Companies that existed before this run, were active, and are still present.
    known_present = L.company_id.in_(
        select(C.id).where(in_source, C.status == Status.active, C.first_seen < ts, C.last_seen == ts)
    )
    lic_readded = and_(lic_in_source, L.status == Status.removed, L.last_seen == ts)
    lic_added = and_(lic_in_source, L.first_seen == ts)
    lic_removed = and_(lic_in_source, L.status == Status.active, L.last_seen < ts)
    counts.licences = {
        "added": count(lt, lic_added),
        "readded": count(lt, lic_readded),
        "removed": count(lt, lic_removed),
    }
    for kind, cond in (("readded", lic_readded), ("added", lic_added), ("removed", lic_removed)):
        log_events(ChangeEntity.licence, kind, and_(cond, known_present), L.company_id, L.visa_route)
    s.execute(update(lt).where(lic_readded).values(status=Status.active, removed_at=None))
    s.execute(update(lt).where(lic_removed).values(status=Status.removed, removed_at=ts))

    ct = Company.__table__
    co_readded = and_(in_source, C.status == Status.removed, C.last_seen == ts)
    co_added = and_(in_source, C.first_seen == ts)
    co_removed = and_(in_source, C.status == Status.active, C.last_seen < ts)
    counts.companies = {
        "added": count(ct, co_added),
        "readded": count(ct, co_readded),
        "removed": count(ct, co_removed),
    }
    no_route = literal(None, type_=L.visa_route.type)
    for kind, cond in (("readded", co_readded), ("added", co_added), ("removed", co_removed)):
        log_events(ChangeEntity.company, kind, cond, C.id, no_route)
    s.execute(update(ct).where(co_readded).values(status=Status.active, removed_at=None))
    s.execute(update(ct).where(co_removed).values(status=Status.removed, removed_at=ts))
