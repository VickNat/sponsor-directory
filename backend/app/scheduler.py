"""Background refreshes: daily cron, on startup, and on demand (POST /refresh).

Every refresh path goes through ``refresh_sources``, which holds ``_refresh_guard`` for the whole
batch, so the daily job, the startup job and manual triggers can never overlap. Ingestion has its
own lock and DB-level guard on top (see app.ingest), which also covers a CLI run in another process.
"""

import logging
import threading
from collections.abc import Callable, Sequence
from datetime import timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.ingest import IngestionInProgress, ingest
from app.models import IngestionRun, RunStatus, utcnow
from app.sources import available_sources

log = logging.getLogger(__name__)

_refresh_guard = threading.Lock()


class RefreshBusy(RuntimeError):
    pass


def refresh_sources(keys: Sequence[str], *, guard_held: bool = False) -> None:
    """Ingest each source in turn. Failures are recorded on the run and logged, never raised.

    ``guard_held`` means the caller already acquired ``_refresh_guard`` (manual trigger) and hands
    over responsibility for releasing it.
    """
    if not guard_held and not _refresh_guard.acquire(blocking=False):
        log.info("refresh of %s skipped: another refresh is in progress", ", ".join(keys))
        return
    try:
        for key in keys:
            try:
                run = ingest(key)
                log.info("refresh %s: run %d %s", key, run.id, run.status.value)
            except IngestionInProgress as exc:
                log.warning("refresh %s skipped: %s", key, exc)
            except Exception:  # never let one source kill the job or the thread
                log.exception("refresh %s crashed", key)
        seed_and_map()
    finally:
        _refresh_guard.release()


def seed_and_map() -> None:
    """After ingesting: refresh seed lists and re-link register records to canonical companies."""
    from app.db import session_scope, vacuum
    from app.entities.mapping import MAPPING_TABLES, map_registers
    from app.entities.seeds import load_seeds

    try:
        with session_scope() as s:
            load_seeds(s)
            report = map_registers(s)
        vacuum(MAPPING_TABLES)
        log.info("mapping: %d records, %d review items queued", report.records, report.review_queued)
    except Exception:
        log.exception("seed/map after refresh failed")


def start_manual_refresh(
    keys: Sequence[str],
    *,
    runner: Callable[..., None] = refresh_sources,
) -> threading.Thread:
    """Start a refresh in a background thread, or raise RefreshBusy if one is already running."""
    if not _refresh_guard.acquire(blocking=False):
        raise RefreshBusy("a refresh is already in progress")
    try:
        thread = threading.Thread(
            target=runner, args=(list(keys),), kwargs={"guard_held": True},
            name="manual-refresh", daemon=True,
        )
        thread.start()
    except Exception:
        _refresh_guard.release()
        raise
    return thread


def sources_needing_startup_refresh(
    factory: sessionmaker[Session], settings: Settings, keys: Sequence[str]
) -> list[str]:
    """Sources whose last successful run is missing or older than the configured age."""
    cutoff = utcnow() - timedelta(hours=settings.startup_refresh_min_age_hours)
    with factory() as s:
        fresh = set(
            s.scalars(
                select(IngestionRun.source)
                .where(IngestionRun.status == RunStatus.success)
                .group_by(IngestionRun.source)
                .having(func.max(IngestionRun.finished_at) >= cutoff)
            )
        )
    return [k for k in keys if k not in fresh]


def build_scheduler(settings: Settings, factory: sessionmaker[Session]) -> BackgroundScheduler:
    keys = sorted(available_sources())
    scheduler = BackgroundScheduler(
        timezone="UTC",
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 3600},
    )
    scheduler.add_job(
        refresh_sources,
        CronTrigger(hour=settings.refresh_hour_utc, minute=settings.refresh_minute_utc, timezone="UTC"),
        args=[keys],
        id="daily-refresh",
        name=f"Daily refresh at {settings.refresh_hour_utc:02d}:{settings.refresh_minute_utc:02d} UTC",
    )
    if settings.refresh_on_startup:
        stale = sources_needing_startup_refresh(factory, settings, keys)
        if stale:
            # No trigger = run once, as soon as the scheduler starts, without blocking startup.
            scheduler.add_job(refresh_sources, args=[stale], id="startup-refresh", name="Startup refresh")
            log.info("startup refresh scheduled for: %s", ", ".join(stale))
        else:
            log.info(
                "startup refresh skipped: every source refreshed within %sh",
                settings.startup_refresh_min_age_hours,
            )
    return scheduler
