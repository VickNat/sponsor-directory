"""Copy this database's curation into another one (production): review decisions and USCIS data.

Curation happens locally. Review decisions are made here, and the USCIS filing names, Tax IDs and
yearly counts need the archive files on this machine (uscis.gov blocks scripted downloads). The
target builds everything else itself (registers, seeds, mapping), so its ids differ and rows are
matched by natural keys:

- companies by seed_key (every review candidate and every USCIS name belongs to a seed company)
- register records by (country, name_key, city_key), the register's own identity
- USCIS names by name

The target's decided review items and its USCIS rows are replaced by the source's: production makes
no decisions and discovers no names of its own. Then the target's US signals are rebuilt. Approved
register records move onto their seed company at the target's next `map` (the daily refresh job
runs one), or now with `remap=True`. Re-mapping reads and rewrites ~100 MB, which is slow from far
away and better done next to the database. Everything happens in one target transaction, so a dry
run rolls it all back. Safe to re-run.
"""

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, delete, insert, select
from sqlalchemy.orm import Session

from app.config import BACKEND_DIR
from app.entities.mapping import MapReport, map_registers
from app.models import (
    CanonicalCompany,
    Company,
    MatchCandidate,
    ReviewStatus,
    USCISPetitioner,
    USCISPetitionerYear,
    USCISTaxID,
)
from app.us import uscis

BATCH = 500
US_TABLES = ["uscis_petitioner_years", "uscis_petitioners", "uscis_tax_ids", "match_candidates"]


class SyncError(Exception):
    pass


@dataclass
class SyncReport:
    decisions: Counter = field(default_factory=Counter)  # (source, status) -> copied
    missing_companies: list[str] = field(default_factory=list)  # source seed_keys not in the target
    missing_records: list[str] = field(default_factory=list)  # decided records not on its registers
    skipped_decisions: int = 0
    petitioners: int = 0
    petitioner_years: int = 0
    tax_ids: int = 0
    skipped_petitioners: int = 0
    map: MapReport | None = None
    us_signals: int = 0


def check_migrated(engine: Engine) -> None:
    """Refuse a target that isn't on this code's latest migration."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    head = ScriptDirectory.from_config(cfg).get_current_head()
    with engine.connect() as conn:
        current = MigrationContext.configure(conn).get_current_revision()
    if current != head:
        raise SyncError(f"The target is at migration {current}, not {head}. "
                        "Run `alembic upgrade head` on it first (the refresh workflow does).")


def run(source: Engine, target: Engine, dry_run: bool = False, remap: bool = False) -> SyncReport:
    check_migrated(target)
    with Session(source) as src, Session(target, expire_on_commit=False) as dst:
        report = sync(src, dst, remap=remap)
        if dry_run:
            dst.rollback()
        else:
            dst.commit()
    return report


def sync(src: Session, dst: Session, remap: bool = False) -> SyncReport:
    r = SyncReport()
    target_seed = dict(dst.execute(
        select(CanonicalCompany.seed_key, CanonicalCompany.id).where(CanonicalCompany.seed_key.is_not(None))
    ).all())
    if not target_seed:
        raise SyncError("The target has no seed companies. Run `refresh-all` (or `seed`) on it first.")
    company: dict[int, int] = {}  # source company id -> target company id
    for cid, seed_key in src.execute(
        select(CanonicalCompany.id, CanonicalCompany.seed_key).where(CanonicalCompany.seed_key.is_not(None))
    ):
        if seed_key in target_seed:
            company[cid] = target_seed[seed_key]
        else:
            r.missing_companies.append(seed_key)

    _sync_decisions(src, dst, company, r)
    _sync_uscis(src, dst, company, r)
    dst.flush()
    if remap:
        r.map = map_registers(dst)
    r.us_signals = uscis.rebuild_us_signals(dst)
    return r


def _chunks(items: Iterable, n: int = BATCH) -> Iterator[list]:
    items = list(items)
    for i in range(0, len(items), n):
        yield items[i : i + n]


def _record_identities(session: Session, where) -> Iterator[tuple[int, tuple[str, str, str]]]:
    for rid, country, name_key, city_key in session.execute(
        select(Company.id, Company.country, Company.name_key, Company.city_key).where(where)
    ):
        yield rid, (country, name_key, city_key)


def _sync_decisions(src: Session, dst: Session, company: dict[int, int], r: SyncReport) -> None:
    decided = src.scalars(
        select(MatchCandidate).where(MatchCandidate.status != ReviewStatus.pending).order_by(MatchCandidate.id)
    ).all()

    # Register decisions point at a record id; translate it through the record's identity.
    source_ids = {int(mc.source_ref) for mc in decided if mc.source != uscis.SOURCE and mc.source_ref.isdigit()}
    identity: dict[int, tuple[str, str, str]] = {}
    for chunk in _chunks(source_ids):
        identity.update(_record_identities(src, Company.id.in_(chunk)))
    target_record: dict[tuple[str, str, str], int] = {}
    for chunk in _chunks({key for _, key, _ in identity.values()}):
        target_record.update((ident, rid) for rid, ident in _record_identities(dst, Company.name_key.in_(chunk)))

    rows = []
    for mc in decided:
        cid = company.get(mc.company_id)
        ref = mc.source_ref
        if mc.source != uscis.SOURCE:
            rid = target_record.get(identity.get(int(ref))) if ref.isdigit() else None
            if rid is None:
                r.missing_records.append(f"{mc.source}: {mc.source_name}")
                continue
            ref = str(rid)
        if cid is None:
            r.skipped_decisions += 1
            continue
        rows.append({
            "company_id": cid, "source": mc.source, "source_ref": ref, "source_name": mc.source_name,
            "method": mc.method, "score": mc.score, "status": mc.status, "created_at": mc.created_at,
            "decided_at": mc.decided_at,
        })

    # Replace the target's decisions, and any pending item for a pair that is now decided.
    dst.execute(delete(MatchCandidate).where(MatchCandidate.status != ReviewStatus.pending))
    pairs = {(row["company_id"], row["source"], row["source_ref"]) for row in rows}
    stale = [
        mid for mid, cid, source, ref in dst.execute(
            select(MatchCandidate.id, MatchCandidate.company_id, MatchCandidate.source, MatchCandidate.source_ref)
        )
        if (cid, source, ref) in pairs
    ]
    for chunk in _chunks(stale):
        dst.execute(delete(MatchCandidate).where(MatchCandidate.id.in_(chunk)))
    for chunk in _chunks(rows):  # small round trips: a slow link drops one huge statement
        dst.execute(insert(MatchCandidate.__table__), chunk)
    r.decisions = Counter((row["source"], row["status"].value) for row in rows)


def _sync_uscis(src: Session, dst: Session, company: dict[int, int], r: SyncReport) -> None:
    """Mirror the USCIS tables: the target ends up with exactly the source's names and counts."""
    dst.execute(delete(USCISPetitionerYear))
    dst.execute(delete(USCISPetitioner))
    dst.execute(delete(USCISTaxID))

    petitioners = src.scalars(select(USCISPetitioner).order_by(USCISPetitioner.id)).all()
    rows = [{
        "company_id": company[p.company_id], "name": p.name, "state": p.state, "city": p.city,
        "method": p.method, "discovered_from": p.discovered_from, "created_at": p.created_at,
    } for p in petitioners if p.company_id in company]
    r.skipped_petitioners = len(petitioners) - len(rows)
    pt = USCISPetitioner.__table__
    new_id: dict[str, int] = {}
    for chunk in _chunks(rows):
        new_id.update(dst.execute(insert(pt).returning(pt.c.name, pt.c.id), chunk).all())
    r.petitioners = len(new_id)

    years = [{
        "petitioner_id": new_id[name], "fiscal_year": fy, "approvals_new": new, "approvals_total": total,
        "denials_total": denied, "measures": measures, "fetched_at": at,
    } for name, fy, new, total, denied, measures, at in src.execute(
        select(USCISPetitioner.name, USCISPetitionerYear.fiscal_year, USCISPetitionerYear.approvals_new,
               USCISPetitionerYear.approvals_total, USCISPetitionerYear.denials_total,
               USCISPetitionerYear.measures, USCISPetitionerYear.fetched_at)
        .join(USCISPetitioner, USCISPetitioner.id == USCISPetitionerYear.petitioner_id)
    ) if name in new_id]
    for chunk in _chunks(years):
        dst.execute(insert(USCISPetitionerYear.__table__), chunk)
    r.petitioner_years = len(years)

    taxes = [{
        "company_id": company[cid], "tax_id": tax, "approvals": n, "discovered_from": origin, "created_at": at,
    } for cid, tax, n, origin, at in src.execute(
        select(USCISTaxID.company_id, USCISTaxID.tax_id, USCISTaxID.approvals, USCISTaxID.discovered_from,
               USCISTaxID.created_at)
    ) if cid in company]
    for chunk in _chunks(taxes):
        dst.execute(insert(USCISTaxID.__table__), chunk)
    r.tax_ids = len(taxes)
