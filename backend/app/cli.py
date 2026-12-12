"""Command-line entry point.

    uv run python -m app.cli sources            # list registered sources
    uv run python -m app.cli fetch uk           # fetch + parse, print sample and summary (no DB)
    uv run python -m app.cli fetch uk --show 50
    uv run python -m app.cli fetch uk --file register.csv   # parse a local copy instead
    uv run python -m app.cli ingest uk          # fetch + store with change detection
    uv run python -m app.cli ingest uk --force  # skip the row-drop health check
    uv run python -m app.cli runs               # recent ingestion runs

  v2 entity resolution:
    uv run python -m app.cli seed               # load S&P 500 + tech seed lists (idempotent)
    uv run python -m app.cli resolve "Google UK Ltd" "Apple (UK) Limited"
    uv run python -m app.cli match-preview uk   # dry run: how seeds match the UK register
    uv run python -m app.cli map                # link register records to canonical companies
    uv run python -m app.cli refresh-all        # ingest every source, then seed + map (CI job)

  US volumes (USCIS H-1B hub, per company only):
    uv run python -m app.cli uscis sizes                    # HEAD-only size check of archive files
    uv run python -m app.cli uscis discover --file ~/Downloads/h1b_datahubexport-202{2,3}.csv
    uv run python -m app.cli uscis probe --years 2024-2026  # respelled names, via Tax IDs
    uv run python -m app.cli uscis fetch --years 2019-2026  # per (petitioner, year), resumable
    uv run python -m app.cli uscis signals | uscis status
    uv run python -m app.cli review list        # pending review items
    uv run python -m app.cli review approve 12 13 | review reject 14
    uv run python -m app.cli review export pending.csv | review import pending.csv

  Job alerts:
    uv run python -m app.cli alerts digest      # dry run: print the emails that are due
    uv run python -m app.cli alerts digest --send

  Partner links:
    uv run python -m app.cli partners stats --days 30   # clicks per partner and placement

  Plans (until payments are on):
    uv run python -m app.cli plans grant someone@example.com --days 30   # adds to a running pass
    uv run python -m app.cli plans revoke someone@example.com | plans list | plans waitlist

  Usage:
    uv run python -m app.cli stats              # accounts, weekly retention, what people use

  Payments (Dodo):
    uv run python -m app.cli billing sync-prices   # country prices on both passes = the pricing page

  Production:
    uv run python -m app.cli sync --dry-run     # copy review decisions + USCIS data to
    uv run python -m app.cli sync               #   SYNC_TARGET_URL (backend/.env); its next map
                                                #   (or --map) applies approved register merges
"""

import argparse
import logging
import resource
import sys
import time
from collections import Counter

import httpx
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


def cmd_seed(_args: argparse.Namespace) -> int:
    from app.db import session_scope
    from app.entities.seeds import load_seeds

    with session_scope() as s:
        r = load_seeds(s)
    print(f"Seeded {r.companies:,} canonical companies ({r.created:,} new, {r.updated:,} updated)")
    if r.unmatched_links:
        print(f"  links.csv names with no seed company: {', '.join(r.unmatched_links)}")
    print(f"  S&P 500: {r.sp500:,}   tech: {r.tech:,}   on both lists: {r.both:,}   aliases: {r.aliases:,}")
    if r.dropped_from_lists:
        print(f"  {r.dropped_from_lists:,} previously seeded companies are no longer on any seed list")
    print(f"  merged groups ({len(r.merges)}):")
    for group in r.merges:
        print("    " + "  +  ".join(group))
    return 0


def _resolver_and_names():
    from app.db import SessionLocal
    from app.entities.resolver import Resolver
    from app.models import CanonicalCompany

    with SessionLocal() as s:
        resolver = Resolver.from_db(s)
        names = dict(s.execute(select(CanonicalCompany.id, CanonicalCompany.canonical_name)).all())
    if not len(resolver):
        sys.exit("No seeded companies yet. Run: uv run python -m app.cli seed")
    return resolver, names


def cmd_resolve(args: argparse.Namespace) -> int:
    from app.entities.normalize import company_key

    resolver, names = _resolver_and_names()
    for raw in args.names:
        cands = resolver.match_name(raw)
        print(f"{raw!r}  ->  key {company_key(raw)!r}")
        if not cands:
            print("    no match")
        for c in cands[:5]:
            print(f"    {c.tier.upper():<6} {c.method:<6} {c.score:>5.0f}  {names[c.company_id]}  (via {c.matched_key!r})")
    return 0


def cmd_match_preview(args: argparse.Namespace) -> int:
    from collections import defaultdict

    from app.db import SessionLocal
    from app.entities.normalize import AUTO
    from app.models import Company, Status

    resolver, names = _resolver_and_names()
    country = {"uk": "GB"}.get(args.country.lower(), args.country.upper())
    auto: dict[int, list[str]] = defaultdict(list)
    review: dict[int, list[tuple[str, str]]] = defaultdict(list)
    scanned = 0
    with SessionLocal() as s:
        rows = s.execute(
            select(Company.name, Company.city).where(
                Company.country == country, Company.status == Status.active
            )
        )
        for name, city in rows:
            scanned += 1
            for c in resolver.match_name(name):
                label = f"{name} ({city})" if city else name
                if c.tier == AUTO:
                    auto[c.company_id].append(label)
                else:
                    review[c.company_id].append((label, c.method))
    seeds = len(resolver)
    found = set(auto) | set(review)
    print(f"Scanned {scanned:,} active {country} register companies against {seeds:,} seeds (dry run)")
    print(f"  seeds with an automatic match: {len(auto):,}  ({len(auto) / seeds:.0%})")
    print(f"  seeds with only review candidates: {len(set(review) - set(auto)):,}")
    print(f"  seeds with no candidate at all: {seeds - len(found):,}")
    print(f"  automatic links: {sum(map(len, auto.values())):,}   review items: {sum(map(len, review.values())):,}")
    by_name = {v: k for k, v in names.items()}
    print("\nSpot checks:")
    for n in args.spot or []:
        cid = by_name.get(n)
        if cid is None:
            print(f"  {n}: not a seeded company")
            continue
        a, r = auto.get(cid, []), review.get(cid, [])
        print(f"  {n}: {len(a)} auto, {len(r)} review")
        for label in a[: args.show]:
            print(f"      AUTO    {label}")
        for label, method in r[: args.show]:
            print(f"      REVIEW  {label}  [{method}]")
    busiest = sorted(review.items(), key=lambda kv: -len(kv[1]))[:8]
    print("\nMost review items (likely name collisions):")
    for cid, items in busiest:
        print(f"  {names[cid]:<28} {len(items):>4}  e.g. {', '.join(l for l, _ in items[:3])}")
    return 0


def _print_map_report(r) -> None:
    print(f"Mapped {r.records:,} register records")
    seed_total = sum(r.linked_to_seed.values())
    print(f"  to seed companies: {seed_total:,}  {dict(r.linked_to_seed)}")
    print(f"  to singleton companies: {r.linked_to_singleton:,}")
    print(f"  links created {r.links_created:,}, changed {r.links_changed:,}; "
          f"singletons created {r.singletons_created:,}, deleted {r.singletons_deleted:,}")
    print(f"  new review items queued: {r.review_queued:,}")
    print(f"  signals rebuilt: {dict(r.signals)}")


def cmd_map(_args: argparse.Namespace) -> int:
    from app.db import session_scope
    from app.entities.mapping import map_registers

    from app.db import vacuum
    from app.entities.mapping import MAPPING_TABLES

    with session_scope() as s:
        report = map_registers(s)
    vacuum(MAPPING_TABLES)
    _print_map_report(report)
    return 0


def cmd_refresh_all(_args: argparse.Namespace) -> int:
    """Ingest every registered source (a failure doesn't stop the others), then seed + map."""
    from app.db import session_scope
    from app.entities.mapping import map_registers
    from app.entities.seeds import load_seeds
    from app.ingest import IngestionInProgress, ingest
    from app.models import RunStatus

    failed = []
    for key in sorted(available_sources()):
        try:
            run = ingest(key)
        except IngestionInProgress as exc:
            print(f"[{key}] not started: {exc}")
            failed.append(key)
            continue
        _print_run(run)
        if run.status is not RunStatus.success:
            failed.append(key)
    from app.db import vacuum
    from app.entities.mapping import MAPPING_TABLES

    with session_scope() as s:
        seeds = load_seeds(s)
        report = map_registers(s)
    vacuum(MAPPING_TABLES)
    print(f"\nSeeds: {seeds.companies:,} companies ({seeds.created:,} new)")
    _print_map_report(report)
    if failed:
        print(f"\nFAILED sources: {', '.join(failed)}")
        return 2
    return 0


def _year_range(values: list[str]) -> list[int]:
    years: set[int] = set()
    for v in values:
        if "-" in v:
            a, b = (int(x) for x in v.split("-", 1))
            years.update(range(a, b + 1))
        else:
            years.add(int(v))
    return sorted(years)


def cmd_uscis(args: argparse.Namespace) -> int:
    from app.db import SessionLocal, session_scope
    from app.models import CanonicalCompany, USCISPetitioner, USCISPetitionerYear
    from app.us import uscis

    if args.action == "sizes":
        with uscis._client() as c:
            for fy in _year_range(args.years or ["2009-2023"]):
                try:
                    r = c.head(uscis.ARCHIVE_FILE.format(fy=fy))
                    size = int(r.headers.get("content-length", 0)) / 2**20
                    print(f"FY{fy}: HTTP {r.status_code}  {size:5.1f} MB")
                except Exception as exc:
                    print(f"FY{fy}: {exc}")
        return 0

    if args.action == "discover":
        with session_scope() as s:
            if args.file:
                r = uscis.discover(s, files=args.file)
            else:
                r = uscis.discover(s, _year_range(args.years or ["2022-2023"]))
        where = "read from local files" if args.file else "streamed, nothing saved to disk"
        print(f"Archive rows: {r.rows:,} ({r.distinct_names:,} distinct petitioner names), {where}")
        print(f"  matched to our companies: {sum(r.accepted.values()):,} names {dict(r.accepted)}")
        print(f"  new petitioner names stored: {r.new_petitioners:,}; companies with names: {r.companies:,}")
        print(f"  Tax IDs stored or updated: {r.tax_ids:,}")
        print(f"  queued for review: {r.review_queued:,}")
        return 0

    if args.action == "probe":
        years = _year_range(args.years or ["2024-2026"])
        with session_scope() as s:
            r = uscis.probe(s, years, concurrency=args.concurrency,
                            progress=lambda i, n: print(f"  {i:,}/{n:,} queries done", flush=True))
            names = dict(s.execute(select(CanonicalCompany.id, CanonicalCompany.canonical_name)).all())
        print(f"Probed {r.tax_ids:,} Tax IDs x {len(years)} years: {r.queries:,} queries, "
              f"{r.failed:,} failed, {r.seconds:.0f}s")
        print(f"  unknown names with decisions: {r.names_seen:,}; accepted {sum(r.accepted.values()):,} "
              f"{dict(r.accepted)}; queued for review {r.review_queued:,}")
        for cid, name, state in sorted(r.new_petitioners, key=lambda x: (names[x[0]], x[1])):
            print(f"  + {names[cid][:26]:<26} <- {name[:50]:<50} {state or ''}")
        for e in r.errors[:15]:
            print(f"  ! {e}")
        print("Next: uscis fetch (counts for the new names), then uscis signals.")
        return 1 if r.failed and r.failed == r.queries else 0

    if args.action == "fetch":
        years = _year_range(args.years or ["2019-2026"])
        with SessionLocal() as s:
            r = uscis.fetch(
                s, years, concurrency=args.concurrency, refetch_years=[max(years)] if args.refetch_latest else [],
                progress=lambda i, n: print(f"  {i:,}/{n:,} queries done", flush=True),
            )
        print(f"Queries planned {r.planned:,}, fetched {r.fetched:,}, failed {r.failed:,}, "
              f"already stored {r.skipped_done:,}, {r.seconds:.0f}s")
        for e in r.errors[:15]:
            print(f"  ! {e}")
        return 1 if r.failed and not r.fetched else 0

    if args.action == "refresh":
        with SessionLocal() as s:
            r = uscis.refresh_recent(
                s, concurrency=args.concurrency,
                progress=lambda i, n: print(f"  {i:,}/{n:,} queries done", flush=True),
            )
        f = r.fetch
        print(f"Re-queried FY{', FY'.join(map(str, r.years)) or ' none'}"
              + (f"; not published yet: FY{', FY'.join(map(str, r.unpublished))}" if r.unpublished else ""))
        print(f"  queries {f.planned:,}, fetched {f.fetched:,}, failed {f.failed:,}, {f.seconds:.0f}s")
        for e in f.errors[:15]:
            print(f"  ! {e}")
        print(f"Rebuilt {r.signals:,} US signals (company x fiscal year)")
        # Fail loudly (GitHub emails) when nothing is published or the hub refuses many queries.
        too_many_failures = f.planned and f.failed > max(5, f.planned // 10)
        return 1 if not r.years or too_many_failures else 0

    if args.action == "signals":
        with session_scope() as s:
            n = uscis.rebuild_us_signals(s)
        print(f"Rebuilt {n:,} US signals (company x fiscal year)")
        return 0

    if args.action == "status":
        with SessionLocal() as s:
            n_pet = s.scalar(select(func.count()).select_from(USCISPetitioner))
            n_co = s.scalar(select(func.count(func.distinct(USCISPetitioner.company_id))))
            n_yr = s.scalar(select(func.count()).select_from(USCISPetitionerYear))
            print(f"{n_pet:,} petitioner names across {n_co:,} companies; {n_yr:,} (name, year) results stored")
            rows = s.execute(
                select(CanonicalCompany.canonical_name, USCISPetitioner.name, USCISPetitioner.state,
                       USCISPetitioner.method)
                .join(CanonicalCompany, CanonicalCompany.id == USCISPetitioner.company_id)
                .order_by(CanonicalCompany.canonical_name, USCISPetitioner.name)
                .limit(args.limit)
            ).all()
            for company, name, state, method in rows:
                print(f"  {company[:26]:<26} <- {name[:44]:<44} {state or '':<3} {method}")
        return 0
    return 1


def cmd_jobs(args: argparse.Namespace) -> int:
    from app.db import SessionLocal
    from app.jobs import ats, detect
    from app.jobs.refresh import refresh_jobs
    from app.models import CanonicalCompany, JobBoard

    if args.action == "fetch":
        with SessionLocal() as s:
            r = refresh_jobs(s, concurrency=args.concurrency, only=args.board)
        print(f"Boards {r.boards}: {r.ok} ok, {r.failed} failed ({r.seconds:.0f}s)")
        print(f"  postings listed {r.listed:,}; in GB/NL/DK/US {r.kept:,}; "
              f"added {r.added:,}, removed {r.removed:,}, dropped from failing boards {r.dropped_stale:,}")
        if r.unmatched:
            print(f"  job_boards.csv names matching no seed company: {', '.join(r.unmatched)}")
        for e in r.errors[:20]:
            print(f"  ! {e}")
        # Fail (GitHub emails) when a large share of boards fail: likely a systemic problem.
        return 1 if r.boards and r.failed > max(3, r.boards // 4) else 0

    if args.action == "indexnow":
        from app import indexnow
        from app.config import get_settings

        site = get_settings().site_url.rstrip("/")
        with SessionLocal() as s:
            urls = indexnow.new_job_urls(s, site)
        if not urls:
            print("IndexNow: no new job pages")
            return 0
        with httpx.Client(timeout=30) as http:
            print(f"IndexNow: sent {indexnow.submit(http, site, urls):,} new job pages")
        return 0

    if args.action == "status":
        with SessionLocal() as s:
            rows = s.execute(
                select(CanonicalCompany.canonical_name, JobBoard.ats, JobBoard.board, JobBoard.jobs_listed,
                       JobBoard.jobs_kept, JobBoard.last_ok_at, JobBoard.last_error)
                .join(CanonicalCompany, CanonicalCompany.id == JobBoard.company_id)
                .order_by(JobBoard.jobs_kept.desc(), CanonicalCompany.canonical_name)
            ).all()
        for name, a, b, listed, kept, ok_at, err in rows:
            when = ok_at.strftime("%Y-%m-%d %H:%M") if ok_at else "never"
            print(f"  {name[:24]:<24} {a:<10} {b:<16} {kept:>5}/{listed:<5} ok {when}"
                  + (f"  ! {err[:60]}" if err else ""))
        print(f"{len(rows)} boards, {sum(r[4] for r in rows):,} roles in GB/NL/DK/US")
        return 0

    if args.action == "detect":
        with SessionLocal() as s, ats.client() as http:
            found = detect.suggest(s, http, concurrency=args.concurrency)
        for g in found:
            print(f"  {g.company[:24]:<24} {g.ats:<10} {g.board:<18} {g.region or '-':<3} "
                  f"{g.postings:>5}  {g.evidence}")
        print(f"{len(found)} suggestions. Check each one, then add the right ones to app/seeds/job_boards.csv.")
        return 0
    return 2


def cmd_alerts(args: argparse.Namespace) -> int:
    from app.config import get_settings
    from app.db import SessionLocal
    from app.digest import run_digest

    with SessionLocal() as s:
        r = run_digest(s, get_settings(), really_send=args.send)
    verb = "sent" if args.send else "would send (dry run; --send to send)"
    print(f"Alerts due {r.due}; emails {verb}: {r.emails}" + (f"; sent {r.sent}, failed {r.failed}" if args.send else ""))
    return 1 if r.failed else 0


def cmd_partners(args: argparse.Namespace) -> int:
    from app.api.partners import click_stats
    from app.db import SessionLocal

    with SessionLocal() as s:
        rows = click_stats(s, args.days)
    for partner, placement, n in rows:
        print(f"  {partner:<20} {placement:<16} {n:>6,}")
    print(f"{sum(r[2] for r in rows):,} partner clicks in the last {args.days} days")
    return 0


def cmd_plans(args: argparse.Namespace) -> int:
    from datetime import timedelta

    from sqlalchemy import text

    from app.db import SessionLocal
    from app.models import UserPlan, utcnow

    with SessionLocal() as s:
        if args.action in ("grant", "revoke"):
            if not args.email:
                print("give the account's email")
                return 2
            uid = s.execute(text("SELECT id FROM auth_user WHERE lower(email) = lower(:e)"), {"e": args.email}).scalar()
            if uid is None:
                print(f"no account with email {args.email}")
                return 1
            row = s.get(UserPlan, uid)
            if args.action == "revoke":
                if row is not None:
                    s.delete(row)
                s.commit()
                print(f"{args.email}: Free")
                return 0
            now = utcnow()
            start = row.period_end if row is not None and row.period_end and row.period_end > now else now
            row = row or UserPlan(user_id=uid, created_at=now)
            row.plan, row.source, row.updated_at = "pro", "manual", now
            row.period_end = None if args.days == 0 else start + timedelta(days=args.days)
            s.add(row)
            s.commit()
            print(f"{args.email}: Pro until {row.period_end:%Y-%m-%d}" if row.period_end else f"{args.email}: Pro, no end")
            return 0
        if args.action == "list":
            for r, email in s.execute(text(
                "SELECT p.period_end, u.email FROM user_plans p JOIN auth_user u ON u.id = p.user_id ORDER BY p.period_end")):
                print(f"  {email:<36} {r or 'no end'}")
            return 0
        rows = s.execute(text("SELECT country, count(*) FROM pro_waitlist GROUP BY country ORDER BY 2 DESC")).all()
        print("Pro waitlist by country: " + (", ".join(f"{c or '??'} {n}" for c, n in rows) or "empty"))
        print(f"{sum(n for _, n in rows)} people")
        return 0


def cmd_stats(args: argparse.Namespace) -> int:
    """Accounts and retention, from our own tables (cookie-free analytics can't see returning people)."""
    from datetime import timedelta

    from sqlalchemy import text

    from app.api.auth import _as_utc
    from app.db import SessionLocal
    from app.models import utcnow

    now = utcnow()
    week, month = now - timedelta(days=7), now - timedelta(days=30)
    with SessionLocal() as s:
        users = {uid: _as_utc(c) for uid, c in s.execute(text("SELECT id, created_at FROM auth_user"))}
        seen = {}  # last activity per user: a session is refreshed once a day while in use
        for uid, u in s.execute(text("SELECT user_id, updated_at FROM auth_session")):
            t = _as_utc(u)
            if t and (uid not in seen or t > seen[uid]):
                seen[uid] = t

        def count(sql: str) -> int:
            return s.execute(text(sql)).scalar() or 0

        made = {
            "saved roles": count("SELECT count(*) FROM saved_jobs"),
            "  applied or further": count("SELECT count(*) FROM saved_jobs WHERE status != 'saved'"),
            "job alerts": count("SELECT count(*) FROM job_alerts"),
            "watched companies": count("SELECT count(*) FROM watched_companies"),
            "API keys": count("SELECT count(*) FROM api_keys WHERE revoked_at IS NULL"),
            "Pro waitlist": count("SELECT count(*) FROM pro_waitlist"),
            "partner clicks (all time)": count("SELECT coalesce(sum(clicks), 0) FROM partner_clicks"),
        }
    new_week = sum(1 for c in users.values() if c and c >= week)
    active_week = {u for u, t in seen.items() if t >= week}
    older = {u for u, c in users.items() if c and c < week}
    returning = len(active_week & older)
    print(f"Accounts: {len(users)} ({new_week} new in 7 days)")
    print(f"Active in 7 days: {len(active_week)}; in 30 days: {sum(1 for t in seen.values() if t >= month)}")
    print(f"Returning (signed up over a week ago, active this week): {returning} of {len(older)}"
          + (f" ({100 * returning / len(older):.0f}%)" if older else ""))
    for k, v in made.items():
        print(f"  {k:<28} {v:>6,}")
    return 0


def cmd_billing(args: argparse.Namespace) -> int:
    from app import billing
    from app.config import get_settings

    settings = get_settings()
    if not (settings.dodo_api_key and billing.product_ids(settings)):
        print("Set DODO_API_KEY and DODO_PRODUCT_MONTH / DODO_PRODUCT_QUARTER first.")
        return 2
    with billing.client(settings) as http:
        for line in billing.sync_prices(http, settings, dry_run=args.dry_run):
            print(line)
    return 0


def cmd_links(args: argparse.Namespace) -> int:
    from app.config import get_settings
    from app.entities import links
    from app.entities.seeds import merge_seeds, read_sp500

    if args.action == "websites":
        sp, _ = merge_seeds(read_sp500())
        names = {c.cik: c.name for c in sp if c.cik}
        with httpx.Client(headers={"User-Agent": get_settings().http_user_agent}, timeout=60) as c:
            sites = links.wikidata_websites(sorted(names), c)
        links.write_websites(sites, names)
        print(f"Wikidata websites for {len(sites)} of {len(names)} S&P 500 companies -> app/seeds/websites.csv")
        return 0

    rows = links.read_links()
    urls = sorted({u for r in rows for u in (r["website"], r["careers_url"]) if u})
    results = links.check_urls(urls)
    by = {"ok": 0, "blocked": 0, "broken": 0}
    for r in results:
        by[r.verdict] += 1
    print(f"Checked {len(results)} links: {by['ok']} ok, {by['blocked']} refuse scripts, {by['broken']} broken")
    for r in sorted(results, key=lambda x: x.verdict):
        if r.verdict != "ok":
            print(f"  {r.verdict:<8} {r.status or '-':<4} {r.url}  {r.error or ''}")
    return 1 if by["broken"] else 0


def cmd_review(args: argparse.Namespace) -> int:
    from pathlib import Path

    from app.db import session_scope
    from app.entities import review
    from app.models import ReviewStatus

    with session_scope() as s:
        if args.action == "list":
            rows = review.pending(s, args.source, args.limit)
            if not rows:
                print("Nothing pending.")
            for mc, company in rows:
                print(f"{mc.id:>6}  {company[:26]:<26} <- {mc.source_name[:44]:<44} {mc.source:<12} {mc.method:<6} {mc.score:>4.0f}")
        elif args.action in ("approve", "reject"):
            status = ReviewStatus.approved if args.action == "approve" else ReviewStatus.rejected
            n = review.decide(s, [int(x) for x in args.items], status)
            print(f"{status.value} {n} item(s)")
        elif args.action == "export":
            n = review.export_csv(s, Path(args.items[0]), args.source)
            print(f"Wrote {n} pending item(s) to {args.items[0]}; fill the 'decision' column, then import it")
        elif args.action == "import":
            a, r, skipped = review.import_csv(s, Path(args.items[0]))
            print(f"approved {a}, rejected {r}, left pending {skipped}")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    from sqlalchemy.engine import make_url

    from app import sync
    from app.config import get_settings
    from app.db import engine, make_engine, vacuum
    from app.entities.mapping import MAPPING_TABLES

    settings = get_settings()
    if not settings.sync_target_url:
        sys.exit("Set SYNC_TARGET_URL (in backend/.env, which git ignores) to the target database, "
                 "e.g. Neon's direct connection string.")
    target_url = make_url(settings.sync_target_url)
    if target_url == make_url(settings.database_url):
        sys.exit("SYNC_TARGET_URL is this database.")
    target = make_engine(settings.sync_target_url)
    where = f"{target_url.host or ''}/{target_url.database or ''}"  # never the password
    print(f"Syncing review decisions + USCIS data to {where}{' (dry run)' if args.dry_run else ''}...")
    t0 = time.monotonic()
    try:
        r = sync.run(engine, target, dry_run=args.dry_run, remap=args.map)
    except sync.SyncError as exc:
        sys.exit(str(exc))
    if not args.dry_run:
        vacuum((MAPPING_TABLES if args.map else ["sponsorship_signals", "canonical_companies"])
               + sync.US_TABLES, bind=target)

    by_source = {f"{source} {status}": n for (source, status), n in sorted(r.decisions.items())}
    print(f"Review decisions copied: {sum(r.decisions.values()):,} {by_source}")
    if r.missing_records:
        print(f"  not on the target's registers (skipped): {len(r.missing_records):,}, e.g. "
              + "; ".join(r.missing_records[:5]))
    if r.missing_companies or r.skipped_decisions or r.skipped_petitioners:
        print(f"  seed companies missing on the target: {len(r.missing_companies):,} "
              f"{r.missing_companies[:5]}; decisions skipped {r.skipped_decisions:,}, "
              f"USCIS names skipped {r.skipped_petitioners:,}")
    print(f"USCIS: {r.petitioners:,} filing names, {r.petitioner_years:,} yearly counts, "
          f"{r.tax_ids:,} Tax IDs (the target's were replaced)")
    print(f"US signals rebuilt on the target: {r.us_signals:,}")
    if r.map:
        print("Re-mapped the target:")
        _print_map_report(r.map)
    else:
        print("Approved register merges apply at the target's next `map`: the refresh workflow "
              "(daily, or Run workflow), or re-run with --map.")
    print(f"{'Dry run: rolled back, nothing written' if args.dry_run else 'Committed'} "
          f"({time.monotonic() - t0:.0f}s).")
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

    sub.add_parser("seed", help="load seed lists into canonical companies").set_defaults(func=cmd_seed)

    p_resolve = sub.add_parser("resolve", help="show how names resolve to canonical companies")
    p_resolve.add_argument("names", nargs="+")
    p_resolve.set_defaults(func=cmd_resolve)

    p_preview = sub.add_parser("match-preview", help="dry run: match seeds against a register")
    p_preview.add_argument("country", help="register country code, e.g. uk/gb")
    p_preview.add_argument("--show", type=int, default=6, help="examples per spot-checked company")
    p_preview.add_argument(
        "--spot", nargs="*",
        default=["Google", "Amazon", "Apple", "Meta", "Microsoft", "Goldman Sachs", "Tata Consultancy Services", "Arm"],
    )
    p_preview.set_defaults(func=cmd_match_preview)

    sub.add_parser("map", help="link register records to canonical companies").set_defaults(func=cmd_map)
    sub.add_parser("refresh-all", help="ingest all sources, then seed + map").set_defaults(func=cmd_refresh_all)

    p_uscis = sub.add_parser("uscis", help="US H-1B volumes from the USCIS hub (per company)")
    p_uscis.add_argument("action", choices=["sizes", "discover", "probe", "fetch", "refresh", "signals", "status"])
    p_uscis.add_argument("--years", nargs="*", help="e.g. 2022 2023 or 2019-2026")
    p_uscis.add_argument("--file", nargs="*", help="browser-downloaded h1b_datahubexport-YYYY.csv files")
    p_uscis.add_argument("--concurrency", type=int, default=2)
    p_uscis.add_argument("--refetch-latest", action="store_true", help="re-query the latest year")
    p_uscis.add_argument("--limit", type=int, default=60)
    p_uscis.set_defaults(func=cmd_uscis)

    p_jobs = sub.add_parser("jobs", help="open roles from companies' public ATS job boards")
    p_jobs.add_argument("action", choices=["fetch", "status", "detect", "indexnow"])
    p_jobs.add_argument("--board", help="fetch only this board (its token, e.g. stripe)")
    p_jobs.add_argument("--concurrency", type=int, default=4)
    p_jobs.set_defaults(func=cmd_jobs)

    p_alerts = sub.add_parser("alerts", help="job alert emails")
    p_alerts.add_argument("action", choices=["digest"])
    p_alerts.add_argument("--send", action="store_true", help="really send (needs RESEND_API_KEY, EMAIL_FROM)")
    p_alerts.set_defaults(func=cmd_alerts)

    p_partners = sub.add_parser("partners", help="partner link clicks")
    p_partners.add_argument("action", choices=["stats"])
    p_partners.add_argument("--days", type=int, default=30)
    p_partners.set_defaults(func=cmd_partners)

    p_plans = sub.add_parser("plans", help="Free/Pro: grant or revoke Pro by hand, list, waitlist")
    p_plans.add_argument("action", choices=["grant", "revoke", "list", "waitlist"])
    p_plans.add_argument("email", nargs="?")
    p_plans.add_argument("--days", type=int, default=30, help="pass length; 0 = no end")
    p_plans.set_defaults(func=cmd_plans)

    sub.add_parser("stats", help="accounts, retention and feature use").set_defaults(func=cmd_stats)

    p_billing = sub.add_parser("billing", help="Dodo Payments: set each pass's country prices")
    p_billing.add_argument("action", choices=["sync-prices"])
    p_billing.add_argument("--dry-run", action="store_true")
    p_billing.set_defaults(func=cmd_billing)

    p_links = sub.add_parser("links", help="company websites (Wikidata) and curated link checks")
    p_links.add_argument("action", choices=["websites", "check"])
    p_links.set_defaults(func=cmd_links)

    p_review = sub.add_parser("review", help="work through uncertain matches")
    p_review.add_argument("action", choices=["list", "approve", "reject", "export", "import"])
    p_review.add_argument("items", nargs="*", help="ids (approve/reject) or a CSV path (export/import)")
    p_review.add_argument("--source")
    p_review.add_argument("--limit", type=int, default=50)
    p_review.set_defaults(func=cmd_review)

    p_sync = sub.add_parser("sync", help="copy review decisions + USCIS data to SYNC_TARGET_URL")
    p_sync.add_argument("--dry-run", action="store_true", help="do everything, then roll back")
    p_sync.add_argument("--map", action="store_true",
                        help="also re-map the target's registers now (reads ~100 MB; slow from afar)")
    p_sync.set_defaults(func=cmd_sync)

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("alembic").setLevel(logging.WARNING)  # sync's migration check
    try:
        return args.func(args)
    except OperationalError as exc:
        if "no such table" in str(exc) or "does not exist" in str(exc):
            sys.exit("Database schema missing. Run: uv run alembic upgrade head")
        raise


if __name__ == "__main__":
    sys.exit(main())
