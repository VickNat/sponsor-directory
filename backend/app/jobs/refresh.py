"""Load the curated job boards (app/seeds/job_boards.csv) and refresh their open roles.

Each board's postings replace what we had for it: new ones are added, changed ones updated, and
ones no longer on the board are deleted, so a filled role disappears within a day. A board that
fails keeps yesterday's roles (one bad response shouldn't empty a company), but only for
STALE_AFTER days: after that its roles are dropped rather than shown as open.

Boards are verified by hand before they go in the CSV (Greenhouse returns the company's name; for
Ashby/Lever we check that postings name the company), so a guessed board name can't attach another
company's jobs. `jobs detect` helps find candidates; it never writes the CSV.
"""

import csv
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

import httpx
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.entities.normalize import company_key
from app.jobs import ats
from app.jobs.locations import ordered
from app.jobs.roles import classify_role
from app.jobs.sponsorship import classify
from app.models import CanonicalCompany, CompanyAlias, HiddenJob, Job, JobBoard, SavedJob, utcnow

SEED = Path(__file__).resolve().parent.parent / "seeds" / "job_boards.csv"
STALE_AFTER = timedelta(days=7)


def forget_jobs(session: Session, where) -> None:
    """Before roles are deleted: saved copies become "closed" (job_id NULL, the snapshot stays) and
    hide marks go. Done here rather than left to ON DELETE rules, which SQLite only enforces with
    a pragma."""
    ids = select(Job.id).where(where).scalar_subquery()
    session.execute(update(SavedJob).where(SavedJob.job_id.in_(ids)).values(job_id=None))
    session.execute(delete(HiddenJob).where(HiddenJob.job_id.in_(ids)))


def read_boards(path: Path = SEED) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        rows = [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]
    for r in rows:
        if r["ats"] not in ats.ATS:
            raise ValueError(f"job_boards.csv: unknown ATS {r['ats']!r} for {r['name']}")
    return rows


@dataclass
class BoardsReport:
    boards: int = 0
    unmatched: list[str] = field(default_factory=list)  # names in the CSV that match no seed company
    removed: int = 0


def sync_boards(session: Session, rows: list[dict] | None = None) -> BoardsReport:
    """Make job_boards match the CSV. Names resolve to seed companies like links.csv does (by
    company key, aliases included); a board for an unknown company is reported and skipped."""
    rows = read_boards() if rows is None else rows
    report = BoardsReport()
    by_key: dict[str, int] = {}
    for cid, name in session.execute(
        select(CanonicalCompany.id, CanonicalCompany.canonical_name).where(CanonicalCompany.seed_key.is_not(None))
    ):
        by_key.setdefault(company_key(name), cid)
    for cid, alias in session.execute(  # curated aliases only, not register/USCIS spellings
        select(CompanyAlias.company_id, CompanyAlias.alias).where(CompanyAlias.source == "seed")
    ):
        by_key.setdefault(company_key(alias), cid)

    existing = {(b.ats, b.board): b for b in session.scalars(select(JobBoard))}
    wanted = set()
    for r in rows:
        cid = by_key.get(company_key(r["name"]))
        if cid is None:
            report.unmatched.append(r["name"])
            continue
        key = (r["ats"], r["board"])
        wanted.add(key)
        b = existing.get(key) or JobBoard(ats=r["ats"], board=r["board"])
        b.company_id, b.region = cid, r.get("region", "")
        session.add(b)
    for key, b in existing.items():
        if key not in wanted:
            # Explicit, not left to ON DELETE CASCADE: SQLite only enforces it with a pragma.
            forget_jobs(session, Job.board_id == b.id)
            session.execute(delete(Job).where(Job.board_id == b.id))
            session.delete(b)
            report.removed += 1
    session.flush()
    report.boards = len(wanted)
    return report


@dataclass
class RefreshReport:
    boards: int = 0
    ok: int = 0
    failed: int = 0
    listed: int = 0  # postings on the boards, every country
    kept: int = 0  # in a country we cover
    added: int = 0
    removed: int = 0
    dropped_stale: int = 0  # roles of boards that kept failing
    unmatched: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    seconds: float = 0.0


DESCRIPTION_MAX = 3000  # enough to describe the role; the full posting stays on the employer's site


def _excerpt(text: str) -> str | None:
    text = (text or "").strip()
    if len(text) <= DESCRIPTION_MAX:
        return text or None
    cut = text[:DESCRIPTION_MAX]
    return cut[: cut.rfind(" ")].rstrip() + "…" if " " in cut else cut


def _int(v) -> int | None:
    try:
        return int(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _apply(session: Session, board: JobBoard, postings: list[ats.Posting], report: RefreshReport) -> None:
    now = utcnow()
    kept = {p.external_id: p for p in ats.in_our_countries(postings)}  # dedupes repeated ids
    existing = {j.external_id: j for j in session.scalars(select(Job).where(Job.board_id == board.id))}
    for ext, p in kept.items():
        j = existing.pop(ext, None)
        if j is None:
            j = Job(board_id=board.id, company_id=board.company_id, external_id=ext, first_seen=now)
            session.add(j)
            report.added += 1
        j.company_id = board.company_id
        j.title, j.url = p.title[:512], p.url[:1024]
        j.department, j.location = p.department, (p.location or "")[:1024]
        j.countries, j.workplace, j.posted_at = ordered(p.countries), p.workplace, p.posted_at
        j.salary_min, j.salary_max = _int(p.salary_min), _int(p.salary_max)
        j.salary_currency = (p.salary_currency or "")[:3] or None
        j.salary_interval = p.salary_interval
        j.sponsorship, j.sponsorship_note, j.relocation = classify(p.text)
        j.role_type, j.level = classify_role(j.title, j.department)
        j.description = _excerpt(p.text)
        j.last_seen = now
    if existing:
        forget_jobs(session, Job.id.in_([j.id for j in existing.values()]))
    for j in existing.values():
        session.delete(j)
    report.removed += len(existing)
    board.last_fetched_at = board.last_ok_at = now
    board.last_error = None
    board.jobs_listed, board.jobs_kept = len(postings), len(kept)
    report.listed += len(postings)
    report.kept += len(kept)


def refresh_jobs(
    session: Session, http: httpx.Client | None = None, concurrency: int = 4, only: str | None = None,
) -> RefreshReport:
    """Sync boards from the CSV, fetch every board (or just `only`), and update the jobs table."""
    started = time.perf_counter()
    report = RefreshReport()
    report.unmatched = sync_boards(session).unmatched
    session.commit()
    boards = [b for b in session.scalars(select(JobBoard).order_by(JobBoard.id)) if not only or b.board == only]
    report.boards = len(boards)

    owns = http is None
    http = http or ats.client()
    try:
        def fetch(b: JobBoard):
            try:
                return ats.fetch_board(http, b.ats, b.board, b.region), None
            except ats.BoardError as exc:
                return None, str(exc)

        # Only the network runs in threads; the session is used from this thread alone.
        with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
            results = list(pool.map(fetch, boards))
    finally:
        if owns:
            http.close()

    now = utcnow()
    for b, (postings, error) in zip(boards, results):
        if error is not None:
            report.failed += 1
            report.errors.append(error)
            b.last_fetched_at, b.last_error = now, error[:2000]
            if b.last_ok_at is None or now - b.last_ok_at > STALE_AFTER:
                forget_jobs(session, Job.board_id == b.id)
                gone = session.execute(delete(Job).where(Job.board_id == b.id)).rowcount or 0
                report.dropped_stale += gone
                b.jobs_kept = 0
        else:
            report.ok += 1
            _apply(session, b, postings, report)
        session.commit()  # per board, so an interruption keeps what's done
    report.seconds = time.perf_counter() - started
    return report
