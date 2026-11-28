"""Command-line entry point.

    uv run python -m app.cli sources            # list registered sources
    uv run python -m app.cli fetch uk           # fetch + parse, print sample and summary (no DB)
    uv run python -m app.cli fetch uk --show 50
"""

import argparse
import logging
import resource
import sys
import time
from collections import Counter

from app.normalize import key
from app.sources import available_sources, get_source


def _peak_rss_mb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024  # bytes vs KiB


def cmd_sources(_args: argparse.Namespace) -> int:
    for k, cls in sorted(available_sources().items()):
        print(f"{k:<6} {cls.country}  {cls.display_name}\n       {cls.homepage_url}")
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    source = get_source(args.source)()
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("sources", help="list registered sources").set_defaults(func=cmd_sources)

    p_fetch = sub.add_parser("fetch", help="fetch and parse a source; print only, no DB writes")
    p_fetch.add_argument("source", choices=sorted(available_sources()))
    p_fetch.add_argument("--show", type=int, default=15, help="sample rows to print (default 15)")
    p_fetch.set_defaults(func=cmd_fetch)

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
