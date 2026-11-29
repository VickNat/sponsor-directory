"""Review queue for uncertain matches. Decisions persist across re-runs.

Bulk workflow: `review export pending.csv`, fill the `decision` column with approve/reject (or
a/r, y/n) in a spreadsheet, then `review import pending.csv`.
"""

import csv
from collections.abc import Iterable
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.entities.resolver import Candidate
from app.models import CanonicalCompany, MatchCandidate, ReviewStatus, utcnow

APPROVE = {"approve", "approved", "a", "y", "yes", "1", "true"}
REJECT = {"reject", "rejected", "r", "n", "no", "0", "false"}
EXPORT_COLUMNS = ["id", "decision", "company", "source", "source_name", "method", "score"]


def queue(session: Session, source: str, items: Iterable[tuple[str, str, Candidate]]) -> int:
    """Add (source_ref, source_name, candidate) proposals. Existing pairs keep their status."""
    existing = {
        (company_id, ref)
        for company_id, ref in session.execute(
            select(MatchCandidate.company_id, MatchCandidate.source_ref).where(
                MatchCandidate.source == source
            )
        )
    }
    added = 0
    for ref, name, c in items:
        if (c.company_id, ref) in existing:
            continue
        session.add(
            MatchCandidate(
                company_id=c.company_id, source=source, source_ref=ref, source_name=name,
                method=c.method, score=c.score, status=ReviewStatus.pending,
            )
        )
        existing.add((c.company_id, ref))
        added += 1
    session.flush()
    return added


def pending(session: Session, source: str | None = None, limit: int | None = None):
    q = (
        select(MatchCandidate, CanonicalCompany.canonical_name)
        .join(CanonicalCompany, CanonicalCompany.id == MatchCandidate.company_id)
        .where(MatchCandidate.status == ReviewStatus.pending)
        .order_by(CanonicalCompany.canonical_name, MatchCandidate.score.desc(), MatchCandidate.id)
    )
    if source:
        q = q.where(MatchCandidate.source == source)
    if limit:
        q = q.limit(limit)
    return session.execute(q).all()


def decide(session: Session, ids: Iterable[int], status: ReviewStatus) -> int:
    n = 0
    for mc in session.scalars(select(MatchCandidate).where(MatchCandidate.id.in_(list(ids)))):
        mc.status = status
        mc.decided_at = utcnow()
        n += 1
    session.flush()
    return n


def export_csv(session: Session, path: Path, source: str | None = None) -> int:
    rows = pending(session, source)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(EXPORT_COLUMNS)
        for mc, company in rows:
            w.writerow([mc.id, "", company, mc.source, mc.source_name, mc.method, f"{mc.score:.0f}"])
    return len(rows)


def import_csv(session: Session, path: Path) -> tuple[int, int, int]:
    """Apply decisions from an exported CSV. Returns (approved, rejected, skipped)."""
    approve, reject, skipped = [], [], 0
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            d = (row.get("decision") or "").strip().lower()
            if d in APPROVE:
                approve.append(int(row["id"]))
            elif d in REJECT:
                reject.append(int(row["id"]))
            else:
                skipped += 1
    return (
        decide(session, approve, ReviewStatus.approved),
        decide(session, reject, ReviewStatus.rejected),
        skipped,
    )
