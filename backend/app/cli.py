"""Command-line entry point.

    uv run python -m app.cli sources            # list registered sources
    uv run python -m app.cli fetch uk           # fetch + parse, print sample and summary (no DB)
    uv run python -m app.cli fetch uk --show 50
    uv run python -m app.cli fetch uk --file register.csv   # parse a local copy instead
    uv run python -m app.cli ingest uk          # fetch + store with change detection
    uv run python -m app.cli ingest uk --force  # skip the row-drop health check
    uv run python -m app.cli runs               # recent ingestion runs
"""

import argparse
import logging
import resource
import sys
import time
from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.normalize import key
from app.sources import RegisterSource, available_sources, get_source


def _peak_rss_mb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024  # bytes vs KiB


def cmd_sources(_args: argparse.Namespace) -> int:
    for k, cls in sorted(available_sources().items()):
        print(f"{k:<6} {cls.country}  {cls.display_name}\n       {cls.homepage_url}")
    return 0


def _make_source(args: argparse.Namespace) -> RegisterSource:
    cls = get_source(args.source)
    if not getattr(args, "file", None):
        return cls()
    try:
        return cls(local_file=args.file)
    except TypeError:
        sys.exit(f"source {args.source!r} does not support --file")


def cmd_fetch(args: argparse.Namespace) -> int:
    source = _make_source(args)
    started = time.perf_counter()
    companies: set[tuple[str, str, str]] = set()
    licences: set[tuple[str, str, str, str]] = set()
    routes: Counter[str] = Counter()
    ratings: Counter[str] = Counter()
    count = 0

    try:
        records = source.fetch()
        for rec in records:
            if count == 0 and source.snapshot:
                print(f"File:      {source.snapshot.file_url}")
                print(f"Published: {source.snapshot.published_at or 'unknown'}\n")
                print(f"{'NAME':<44} {'CITY':<18} {'REGION':<14} {'ROUTE':<34} RATING")
            if count < args.show:
                print(
                    f"{rec.name[:43]:<44} {(rec.city or '')[:17]:<18} {(rec.region or '')[:13]:<14} "
                    f"{rec.visa_route[:33]:<34} {rec.tier} / {rec.rating}"
                )
            count += 1
            company = (rec.country, key(rec.name), key(rec.city))
            companies.add(company)
            licences.add((*company, rec.visa_route))
            routes[rec.visa_route] += 1
            ratings[f"{rec.tier} / {rec.rating}"] += 1
    finally:
        source.close()

    elapsed = time.perf_counter() - started
    stats = getattr(source, "stats", None)
    print(f"\n── Summary ({args.source}) " + "─" * 50)
    if stats is not None:
        print(f"Rows read:            {stats.rows_read:,}")
        print(f"Skipped:              {sum(stats.skipped.values()):,} {dict(stats.skipped) or ''}")
        print(f"Rows w/ decode errors:{stats.rows_with_decode_errors:>8,}")
    print(f"Records yielded:      {count:,}")
    print(f"Distinct companies:   {len(companies):,}   (country + name + city)")
    print(f"Distinct licences:    {len(licences):,}   (company + route)")
    print(f"Duplicate rows:       {count - len(licences):,}   (same company + route; merged at ingest)")
    print(f"Time: {elapsed:.1f}s   Peak RSS: {_peak_rss_mb():.0f} MB (includes this summary's sets)")
    print("\nVisa routes:")
    for route, n in routes.most_common():
        print(f"  {n:>8,}  {route}")
    print("\nTier / rating:")
    for rating, n in ratings.most_common():
        print(f"  {n:>8,}  {rating}")
    return 0 if count else 1


def _print_run(run) -> None:
    took = (run.finished_at - run.started_at).total_seconds() if run.finished_at else None
    print(f"Run #{run.id} [{run.source}] {run.status.value.upper()}" + (f" in {took:.1f}s" if took else ""))
    print(f"  rows fetched:   {run.rows_fetched:,}")
    print(f"  companies:      +{run.added:,} added/re-added, -{run.removed:,} removed")
    if run.source_published_at:
        print(f"  published:      {run.source_published_at:%Y-%m-%d %H:%M} UTC")
    if run.source_file_url:
        print(f"  file:           {run.source_file_url}")
    if run.error:
        print(f"  error:          {run.error}")


def cmd_ingest(args: argparse.Namespace) -> int:
    from app.db import SessionLocal
    from app.ingest import IngestionInProgress, ingest
    from app.models import ChangeEvent, Company, IngestionRun, Licence, RunStatus, Status

    source = _make_source(args)
    try:
        run = ingest(source, force=args.force)
    except IngestionInProgress as exc:
        print(f"Not started: {exc}")
        return 3
    finally:
        source.close()

    _print_run(run)
    with SessionLocal() as s:
        events = s.execute(
            select(ChangeEvent.entity, ChangeEvent.kind, func.count())
            .where(ChangeEvent.run_id == run.id)
            .group_by(ChangeEvent.entity, ChangeEvent.kind)
        ).all()
        if run.status is RunStatus.success:
            successes = s.scalar(
                select(func.count()).where(
                    IngestionRun.source == run.source,
                    IngestionRun.status == RunStatus.success,
                    IngestionRun.id <= run.id,
                )
            )
            if successes == 1:
                print("  change events:  none (baseline run: first successful load of this source)")
            elif events:
                print("  change events:  " + ", ".join(f"{e.value} {k.value} {n:,}" for e, k, n in events))
            else:
                print("  change events:  none")
        print("\nDatabase now:")
        for model in (Company, Licence):
            rows = dict(s.execute(select(model.status, func.count()).group_by(model.status)).all())
            print(
                f"  {model.__tablename__:<10} active {rows.get(Status.active, 0):>9,}"
                f"   removed {rows.get(Status.removed, 0):>7,}"
            )
    return 0 if run.status is RunStatus.success else 2


def cmd_runs(args: argparse.Namespace) -> int:
    from app.db import SessionLocal
    from app.models import IngestionRun

    with SessionLocal() as s:
        q = select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(args.limit)
        if args.source:
            q = q.where(IngestionRun.source == args.source)
        runs = s.scalars(q).all()
    if not runs:
        print("No ingestion runs yet.")
        return 0
    print(f"{'ID':>4}  {'SOURCE':<6} {'STARTED (UTC)':<17} {'STATUS':<8} {'ROWS':>9} {'ADDED':>8} {'REMOVED':>8}  ERROR")
    for r in runs:
        print(
            f"{r.id:>4}  {r.source:<6} {r.started_at:%Y-%m-%d %H:%M}  {r.status.value:<8} "
            f"{r.rows_fetched:>9,} {r.added:>8,} {r.removed:>8,}  {(r.error or '')[:70]}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("sources", help="list registered sources").set_defaults(func=cmd_sources)

    p_fetch = sub.add_parser("fetch", help="fetch and parse a source; print only, no DB writes")
    p_fetch.add_argument("source", choices=sorted(available_sources()))
    p_fetch.add_argument("--show", type=int, default=15, help="sample rows to print (default 15)")
    p_fetch.add_argument("--file", help="parse a local copy of the register instead of downloading")
    p_fetch.set_defaults(func=cmd_fetch)

    p_ingest = sub.add_parser("ingest", help="fetch a source and store it with change detection")
    p_ingest.add_argument("source", choices=sorted(available_sources()))
    p_ingest.add_argument("--file", help="ingest a local copy of the register instead of downloading")
    p_ingest.add_argument(
        "--force", action="store_true", help="skip the row-drop health check (never the 0-row check)"
    )
    p_ingest.set_defaults(func=cmd_ingest)

    p_runs = sub.add_parser("runs", help="list recent ingestion runs")
    p_runs.add_argument("--source")
    p_runs.add_argument("--limit", type=int, default=10)
    p_runs.set_defaults(func=cmd_runs)

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        return args.func(args)
    except OperationalError as exc:
        if "no such table" in str(exc) or "does not exist" in str(exc):
            sys.exit("Database schema missing. Run: uv run alembic upgrade head")
        raise


if __name__ == "__main__":
    sys.exit(main())
