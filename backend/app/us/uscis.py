"""USCIS H-1B Employer Data Hub, pulled per company: never a bulk download of current data.

Two steps:

1. **Discover** which exact petitioner names belong to our canonical companies. The hub can only
   be filtered by an exact name ("GOOGLE LLC", not "GOOGLE"), and a company files under several
   ("AMAZON.COM SERVICES LLC", "AMAZON WEB SERVICES INC"). Names come from the hub's small
   archived yearly exports (~2-6 MB, FY2009-FY2023, uscis.gov/archive). They are streamed and
   filtered in memory, never written to disk, and capped at ARCHIVE_MAX_BYTES. Names are matched
   with the resolver:
   - AUTO match: accepted.
   - Exact match REVIEW-tier, but the petitioner's state equals the company's HQ state: accepted
     ("APPLE INC" in CA for Apple).
   - Otherwise: queued for human review (source "us_uscis").

2. **Fetch** decisions per (petitioner name, fiscal year) from the hub's dashboard CSV export,
   filtered by name and year. Each response is a few KB, capped at QUERY_MAX_BYTES and checked to
   be for the requested name and year, so a silently ignored filter can never turn into a bulk
   download.

Counts are USCIS *decisions* (approvals/denials) on petitions, by federal fiscal year (Oct-Sep).
"""

import csv
import io
import logging
import threading
import time
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from urllib.parse import quote

import httpx
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.entities import review
from app.entities.normalize import AUTO, REVIEW
from app.entities.presence import refresh_sponsor_countries
from app.entities.resolver import Resolver
from app.models import (
    CanonicalCompany,
    MatchCandidate,
    ReviewStatus,
    SponsorshipSignal,
    USCISPetitioner,
    USCISPetitionerYear,
    utcnow,
)

log = logging.getLogger(__name__)

SOURCE = "us_uscis"
HUB_URL = "https://www.uscis.gov/tools/reports-and-studies/h-1b-employer-data-hub"
ARCHIVE_PAGE = "https://www.uscis.gov/archive/h-1b-employer-data-hub-files"
ARCHIVE_FILE = "https://www.uscis.gov/sites/default/files/document/data/h1b_datahubexport-{fy}.csv"
QUERY_URL = "https://bigdataanalyticspub-sb.uscis.dhs.gov/views/H1BEmployerDataHub-Final/H1BPublic.csv"
# Dashboard filter fields, exactly as Tableau names them (note the 3 trailing spaces: without
# them the year filter is silently ignored and the latest year is returned).
NAME_FIELD = "Employer (Petitioner) Name"
YEAR_FIELD = "Fiscal Year   "

ARCHIVE_MAX_BYTES = 50 * 2**20
QUERY_MAX_BYTES = 2 * 2**20


class USCISError(RuntimeError):
    pass


def _client() -> httpx.Client:
    s = get_settings()
    return httpx.Client(
        headers={"User-Agent": s.http_user_agent},
        timeout=httpx.Timeout(s.http_timeout_seconds, connect=15.0),
        follow_redirects=True,
        transport=httpx.HTTPTransport(retries=2),
    )


def _capped_text(resp: httpx.Response, limit: int, what: str) -> Iterator[str]:
    """Decode a streamed response line by line, aborting if it exceeds `limit` bytes."""
    seen = 0

    def chunks() -> Iterator[bytes]:
        nonlocal seen
        for chunk in resp.iter_bytes():
            seen += len(chunk)
            if seen > limit:
                raise USCISError(f"{what}: response exceeded {limit // 2**20} MB, aborted")
            yield chunk

    buf = b""
    for chunk in chunks():
        buf += chunk
        *lines, buf = buf.split(b"\n")
        for line in lines:
            yield line.decode("utf-8-sig", errors="replace") + "\n"
    if buf:
        yield buf.decode("utf-8-sig", errors="replace")


# -- 1. discovery ---------------------------------------------------------------------------------


@dataclass
class ArchiveRow:
    name: str
    state: str | None
    city: str | None
    approvals: int


def stream_archive(client: httpx.Client, fy: int) -> Iterator[ArchiveRow]:
    """Rows of one archived yearly export, streamed (never stored).

    Note: uscis.gov sits behind an Akamai bot filter that currently refuses Python HTTP clients
    (HTTP 403). We do not work around that; download the yearly files in a browser and use
    read_archive_file() instead.
    """
    url = ARCHIVE_FILE.format(fy=fy)
    with client.stream("GET", url) as resp:
        if resp.status_code != 200:
            hint = " (uscis.gov blocks scripted downloads; download in a browser and pass --file)" \
                if resp.status_code == 403 else ""
            raise USCISError(f"{url}: HTTP {resp.status_code}{hint}")
        yield from _archive_rows(csv.reader(_capped_text(resp, ARCHIVE_MAX_BYTES, url)), url)


def read_archive_file(path) -> Iterator[ArchiveRow]:
    """Rows of a yearly export downloaded by hand (h1b_datahubexport-YYYY.csv)."""
    from pathlib import Path

    path = Path(path)
    if path.stat().st_size > ARCHIVE_MAX_BYTES:
        raise USCISError(f"{path}: larger than {ARCHIVE_MAX_BYTES // 2**20} MB; not an archive export?")
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as f:
        yield from _archive_rows(csv.reader(f), str(path))


def _archive_rows(reader, where: str) -> Iterator[ArchiveRow]:
    """Parse an archive export. Column names vary by year ("Initial Approval(s)")."""
    header = [h.strip().casefold() for h in next(reader, [])]

    def col(*names: str) -> int:
        for n in names:
            if n in header:
                return header.index(n)
        raise USCISError(f"{where}: missing column {names[0]!r}; got {header}")

    i_name, i_state, i_city = col("employer"), col("state"), col("city")
    i_appr = [col("initial approval", "initial approvals"),
              col("continuing approval", "continuing approvals")]
    for row in reader:
        if len(row) <= max(i_name, i_state, i_city, *i_appr):
            continue
        name = " ".join(row[i_name].split())
        if not name:
            continue
        appr = sum(int(row[i] or 0) for i in i_appr if row[i].strip().isdigit())
        yield ArchiveRow(name, row[i_state].strip() or None, row[i_city].strip() or None, appr)


@dataclass
class DiscoveryReport:
    rows: int = 0
    distinct_names: int = 0
    accepted: Counter = field(default_factory=Counter)  # by method
    new_petitioners: int = 0
    review_queued: int = 0
    companies: int = 0


def discover(
    session: Session,
    years: Iterable[int] = (),
    client: httpx.Client | None = None,
    files: Iterable = (),
) -> DiscoveryReport:
    """Match archive petitioner names to canonical companies. Reads local `files` if given
    (browser-downloaded exports), otherwise streams the archived `years` from uscis.gov."""
    report = DiscoveryReport()
    files = list(files)
    resolver = Resolver.from_db(session)
    hq = {cid: (country, region) for cid, country, region in session.execute(
        select(CanonicalCompany.id, CanonicalCompany.hq_country, CanonicalCompany.hq_region))}
    decided = {(ref, cid): status for ref, cid, status in session.execute(
        select(MatchCandidate.source_ref, MatchCandidate.company_id, MatchCandidate.status)
        .where(MatchCandidate.source == SOURCE, MatchCandidate.status != ReviewStatus.pending))}

    # Aggregate the archive by exact petitioner name: approvals, most common state/city.
    names: dict[str, dict] = {}
    years = sorted(set(years))

    def take(rows: Iterable[ArchiveRow]) -> None:
        for row in rows:
            report.rows += 1
            n = names.setdefault(row.name, {"approvals": 0, "places": Counter()})
            n["approvals"] += row.approvals
            n["places"][(row.state, row.city)] += 1

    if files:
        for path in files:
            take(read_archive_file(path))
    else:
        owns = client is None
        client = client or _client()
        try:
            for fy in years:
                take(stream_archive(client, fy))
        finally:
            if owns:
                client.close()
    report.distinct_names = len(names)

    existing = set(session.scalars(select(USCISPetitioner.name)))
    accepted: list[dict] = []
    to_review: list[tuple[str, str, object]] = []
    if files:
        from pathlib import Path

        src_label = ("files " + ",".join(Path(f).name for f in files))[:64]
    else:
        src_label = f"archive FY{years[0]}-{years[-1]}" if len(years) > 1 else f"archive FY{years[0]}"
    for name, info in names.items():
        state, city = info["places"].most_common(1)[0][0]
        cands = [c for c in resolver.match_name(name) if decided.get((name[:128], c.company_id)) != ReviewStatus.rejected]
        if not cands:
            continue
        approved = [c for c in cands if decided.get((name[:128], c.company_id)) == ReviewStatus.approved]
        auto = [c for c in cands if c.tier == AUTO]
        same_state = [c for c in cands if c.method == "exact" and c.tier == REVIEW
                      and hq.get(c.company_id) == ("US", state)]
        if approved:
            pick, method = approved[0], "approved"
        elif len(auto) == 1:
            pick, method = auto[0], auto[0].method
        elif len(same_state) == 1:
            pick, method = same_state[0], "exact+state"
        else:
            to_review.extend((name[:128], name, c) for c in cands)
            continue
        report.accepted[method] += 1
        if name not in existing:
            accepted.append({"company_id": pick.company_id, "name": name, "state": state, "city": city,
                             "method": method, "discovered_from": src_label, "created_at": utcnow()})
            existing.add(name)

    if accepted:
        session.execute(insert(USCISPetitioner.__table__), accepted)
    report.new_petitioners = len(accepted)
    # Pending review items are moot for names that are now petitioners.
    known = list(session.scalars(select(USCISPetitioner.name)))
    for i in range(0, len(known), 500):
        session.execute(delete(MatchCandidate).where(
            MatchCandidate.source == SOURCE, MatchCandidate.status == ReviewStatus.pending,
            MatchCandidate.source_ref.in_([n[:128] for n in known[i:i + 500]])))
    report.review_queued = review.queue(session, SOURCE, to_review)
    report.companies = len(set(session.scalars(select(USCISPetitioner.company_id))))
    session.flush()
    return report


# -- 2. per-company, per-year fetch ---------------------------------------------------------------


@dataclass
class YearCounts:
    approvals_new: int = 0
    approvals_total: int = 0
    denials_total: int = 0
    measures: dict = field(default_factory=dict)


def query_url(name: str, fy: int) -> str:
    return f"{QUERY_URL}?{quote(YEAR_FIELD, safe='')}={fy}&{quote(NAME_FIELD, safe='')}={quote(name, safe='')}"


def parse_query_csv(lines: Iterable[str], name: str, fy: int) -> YearCounts:
    """Sum one (name, year) dashboard export. Raises if any row is for another name or year."""
    counts = YearCounts()
    measures: Counter = Counter()
    for r in csv.DictReader(lines):
        r = {k.strip(): v for k, v in r.items() if k}
        got_name, got_fy = r.get("Employer (Petitioner) Name", ""), r.get("Fiscal Year", "")
        if got_name.strip() != name or got_fy.strip() != str(fy):
            raise USCISError(f"filter not applied: asked {name!r} FY{fy}, got {got_name!r} FY{got_fy}")
        measure = (r.get("Measure Names") or "").strip()
        value = int((r.get("Measure Values") or "0").replace(",", "").strip() or 0)
        measures[measure] += value
    counts.measures = dict(measures)
    counts.approvals_new = measures.get("New Employment Approval", 0)
    counts.approvals_total = sum(v for k, v in measures.items() if k.endswith("Approval"))
    counts.denials_total = sum(v for k, v in measures.items() if k.endswith("Denial"))
    return counts


def fetch_year(client: httpx.Client, name: str, fy: int) -> YearCounts:
    url = query_url(name, fy)
    with client.stream("GET", url) as resp:
        if resp.status_code != 200:
            raise USCISError(f"{name} FY{fy}: HTTP {resp.status_code}")
        return parse_query_csv(_capped_text(resp, QUERY_MAX_BYTES, f"{name} FY{fy}"), name, fy)


@dataclass
class FetchReport:
    planned: int = 0
    fetched: int = 0
    failed: int = 0
    skipped_done: int = 0
    seconds: float = 0.0
    errors: list[str] = field(default_factory=list)


def fetch(
    session: Session,
    years: Iterable[int],
    concurrency: int = 2,
    refetch_years: Iterable[int] = (),
    client: httpx.Client | None = None,
    pause: float = 0.2,
    progress=None,
) -> FetchReport:
    """Fetch (petitioner, fiscal year) pairs not yet stored, plus any year in refetch_years (the
    current year changes until it closes). Resumable: stored pairs are skipped next time."""
    report = FetchReport()
    years, refetch = sorted(set(years)), set(refetch_years)
    petitioners = session.execute(select(USCISPetitioner.id, USCISPetitioner.name)).all()
    done = {(pid, fy) for pid, fy in session.execute(
        select(USCISPetitionerYear.petitioner_id, USCISPetitionerYear.fiscal_year))}
    todo = []
    for pid, name in petitioners:
        for fy in years:
            if (pid, fy) in done and fy not in refetch:
                report.skipped_done += 1
            else:
                todo.append((pid, name, fy))
    report.planned = len(todo)
    if not todo:
        return report

    owns = client is None
    client = client or _client()
    lock = threading.Lock()
    started = time.perf_counter()

    def work(item):
        pid, name, fy = item
        counts = fetch_year(client, name, fy)
        time.sleep(pause)  # be polite to the dashboard server
        return pid, fy, counts

    try:
        with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
            futures = {pool.submit(work, item): item for item in todo}
            for i, fut in enumerate(as_completed(futures), start=1):
                pid, name, fy = futures[fut]
                try:
                    _, _, c = fut.result()
                except Exception as exc:  # one bad name/year never stops the batch
                    report.failed += 1
                    report.errors.append(f"{name} FY{fy}: {exc}")
                    continue
                with lock:
                    session.execute(delete(USCISPetitionerYear).where(
                        USCISPetitionerYear.petitioner_id == pid, USCISPetitionerYear.fiscal_year == fy))
                    session.add(USCISPetitionerYear(
                        petitioner_id=pid, fiscal_year=fy, approvals_new=c.approvals_new,
                        approvals_total=c.approvals_total, denials_total=c.denials_total,
                        measures=c.measures, fetched_at=utcnow()))
                    report.fetched += 1
                    if i % 50 == 0:
                        session.commit()  # checkpoint progress so an interruption loses little
                        if progress:
                            progress(i, len(todo))
    finally:
        session.commit()
        if owns:
            client.close()
    report.seconds = time.perf_counter() - started
    return report


# -- 3. signals -----------------------------------------------------------------------------------


def rebuild_us_signals(session: Session) -> int:
    """One us_uscis signal per (company, fiscal year), summing its petitioners."""
    session.execute(delete(SponsorshipSignal).where(SponsorshipSignal.source == SOURCE))
    agg: dict[tuple[int, int], dict] = defaultdict(lambda: {"new": 0, "total": 0, "denied": 0,
                                                             "petitioners": set(), "at": None})
    for cid, pname, fy, new, total, denied, at in session.execute(
        select(USCISPetitioner.company_id, USCISPetitioner.name, USCISPetitionerYear.fiscal_year,
               USCISPetitionerYear.approvals_new, USCISPetitionerYear.approvals_total,
               USCISPetitionerYear.denials_total, USCISPetitionerYear.fetched_at)
        .join(USCISPetitionerYear, USCISPetitionerYear.petitioner_id == USCISPetitioner.id)
    ):
        a = agg[(cid, fy)]
        a["new"] += new
        a["total"] += total
        a["denied"] += denied
        if total or denied:
            a["petitioners"].add(pname)
        a["at"] = at if a["at"] is None else max(a["at"], at)
    rows = [{
        "company_id": cid, "source": SOURCE, "country": "US", "can_sponsor": a["total"] > 0,
        "year": fy, "approvals_new": a["new"], "approvals_total": a["total"],
        "denials_total": a["denied"], "details": {"petitioners": sorted(a["petitioners"])},
        "source_url": HUB_URL, "last_updated": a["at"],
    } for (cid, fy), a in agg.items()]
    if rows:
        session.execute(insert(SponsorshipSignal.__table__), rows)
    session.flush()
    refresh_sponsor_countries(session)
    return len(rows)
