"""Map register records (the source layer) onto canonical companies and rebuild their signals.

For every register record, in order of precedence:
1. an approved review decision         -> link to that company ("approved")
2. a "manual" link already in place      -> keep it
3. exactly one AUTO match to a seed      -> link to that seed company ("exact")
4. otherwise                             -> link to a *singleton* company shared by all records
   with the same name key in the same country (one employer licensed at several sites is one
   company), and queue any REVIEW candidates for a human.

Canonical ids are stable across runs (they end up in URLs): existing links and singletons are
reused, and only singletons left with no records are deleted. Register signals are rebuilt from
scratch on every run: one row per (company, source) with the current status and details.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from sqlalchemy import bindparam, delete, insert, select, update
from sqlalchemy.orm import Session

from app.entities import review
from app.entities.normalize import AUTO, REVIEW, company_key
from app.entities.presence import refresh_sponsor_countries
from app.entities.resolver import Resolver
from app.models import (
    CanonicalCompany,
    Company,
    CompanySourceLink,
    Licence,
    MatchCandidate,
    ReviewStatus,
    SponsorshipSignal,
    Status,
    utcnow,
)
from app.sources import available_sources

# v1 source key -> signal source name used in the canonical layer and the API.
SIGNAL_SOURCES = {"uk": "uk_register", "nl": "nl_ind", "dk": "dk_siri"}
MAX_DETAIL_ITEMS = 10
# Rewritten on every mapping run; vacuum afterwards on Postgres (see app.db.vacuum).
MAPPING_TABLES = ["sponsorship_signals", "company_source_links", "canonical_companies"]


def signal_source(source_key: str) -> str:
    return SIGNAL_SOURCES.get(source_key, source_key)


@dataclass
class MapReport:
    records: int = 0
    linked_to_seed: Counter = field(default_factory=Counter)  # by method
    linked_to_singleton: int = 0
    singletons_created: int = 0
    singletons_deleted: int = 0
    links_created: int = 0
    links_changed: int = 0
    review_queued: int = 0
    signals: Counter = field(default_factory=Counter)  # by source


def map_registers(session: Session) -> MapReport:
    report = MapReport()
    resolver = Resolver.from_db(session)
    now = utcnow()

    approved: dict[tuple[str, str], int] = {}
    rejected: set[tuple[str, str, int]] = set()
    for cid, src, ref, status in session.execute(
        select(MatchCandidate.company_id, MatchCandidate.source, MatchCandidate.source_ref,
               MatchCandidate.status).where(MatchCandidate.status != ReviewStatus.pending)
    ):
        if status is ReviewStatus.approved:
            approved[(src, ref)] = cid
        else:
            rejected.add((src, ref, cid))

    links: dict[int, tuple[int, str]] = {
        rid: (cid, method)
        for rid, cid, method in session.execute(
            select(CompanySourceLink.source_company_id, CompanySourceLink.company_id,
                   CompanySourceLink.method)
        )
    }
    seedless = {
        cid: (country, key)
        for cid, country, key in session.execute(
            select(CanonicalCompany.id, CanonicalCompany.hq_country, CanonicalCompany.name_key)
            .where(CanonicalCompany.seed_key.is_(None))
        )
    }
    singleton_of_group: dict[tuple[str, str], int] = {}
    for cid, method in links.values():
        if method == "singleton" and cid in seedless:
            singleton_of_group.setdefault(seedless[cid], cid)

    # -- decide a target for every record ---------------------------------------------------------
    desired: dict[int, tuple[object, str, float | None]] = {}
    new_groups: dict[tuple[str, str], str] = {}  # group -> display name for a new singleton
    to_review: dict[str, list] = defaultdict(list)

    records = session.execute(
        select(Company.id, Company.source, Company.country, Company.name, Company.name_key)
    ).all()
    report.records = len(records)
    for rid, source, country, name, v1_key in records:
        src, ref = signal_source(source), str(rid)
        if (src, ref) in approved:
            desired[rid] = (approved[(src, ref)], "approved", None)
            continue
        current = links.get(rid)
        if current and current[1] == "manual":
            desired[rid] = (current[0], "manual", None)
            continue
        cands = [c for c in resolver.match_name(name) if (src, ref, c.company_id) not in rejected]
        auto = [c for c in cands if c.tier == AUTO]
        if len(auto) == 1:
            desired[rid] = (auto[0].company_id, auto[0].method, auto[0].score)
            continue
        to_review[src].extend(
            (ref, name, c) for c in cands if c.tier == REVIEW or len(auto) > 1
        )
        group = (country, company_key(name) or v1_key)
        if group in singleton_of_group:
            desired[rid] = (singleton_of_group[group], "singleton", None)
        else:
            new_groups.setdefault(group, name)
            desired[rid] = (group, "singleton", None)

    for src, items in to_review.items():
        report.review_queued += review.queue(session, src, items)

    # Pending review items are moot for records now linked to a seed company.
    seeded_refs: dict[str, list[str]] = defaultdict(list)
    sources_of = {rid: signal_source(source) for rid, source, *_ in records}
    for rid, (target, method, _score) in desired.items():
        if method != "singleton":
            seeded_refs[sources_of[rid]].append(str(rid))
    for src, refs in seeded_refs.items():
        for i in range(0, len(refs), 500):
            session.execute(
                delete(MatchCandidate).where(
                    MatchCandidate.status == ReviewStatus.pending,
                    MatchCandidate.source == src,
                    MatchCandidate.source_ref.in_(refs[i : i + 500]),
                )
            )

    # -- create new singleton companies -----------------------------------------------------------
    if new_groups:
        ct = CanonicalCompany.__table__
        rows = [
            {"canonical_name": name, "name_key": key, "seed_key": None, "hq_country": country,
             "is_tech": False, "created_at": now, "updated_at": now}
            for (country, key), name in new_groups.items()
        ]
        result = session.execute(
            insert(ct).returning(ct.c.id, ct.c.hq_country, ct.c.name_key), rows
        )
        for cid, country, key in result:
            singleton_of_group[(country, key)] = cid
        report.singletons_created = len(rows)

    # -- apply link changes -----------------------------------------------------------------------
    lt = CompanySourceLink.__table__
    inserts, updates = [], []
    for rid, (target, method, score) in desired.items():
        cid = singleton_of_group[target] if isinstance(target, tuple) else target
        if method == "singleton":
            report.linked_to_singleton += 1
        else:
            report.linked_to_seed[method] += 1
        current = links.get(rid)
        if current is None:
            inserts.append({"source_company_id": rid, "company_id": cid, "method": method,
                            "score": score, "created_at": now})
        elif current != (cid, method):
            updates.append({"b_rid": rid, "b_cid": cid, "b_method": method, "b_score": score})
    if inserts:
        session.execute(insert(lt), inserts)
    if updates:
        session.execute(
            update(lt)
            .where(lt.c.source_company_id == bindparam("b_rid"))
            .values(company_id=bindparam("b_cid"), method=bindparam("b_method"),
                    score=bindparam("b_score")),
            updates,
        )
    report.links_created, report.links_changed = len(inserts), len(updates)

    # -- rebuild register signals, then drop singletons nothing points at any more ----------------
    register_sources = {signal_source(k) for k in available_sources()} | {
        signal_source(s) for (_, s, *_rest) in records
    }
    session.execute(delete(SponsorshipSignal).where(SponsorshipSignal.source.in_(register_sources)))
    report.signals = _rebuild_register_signals(session, now)

    ct = CanonicalCompany.__table__
    orphans = select(ct.c.id).where(
        ct.c.seed_key.is_(None),
        ct.c.id.not_in(select(lt.c.company_id)),
        ct.c.id.not_in(select(SponsorshipSignal.company_id)),
    )
    report.singletons_deleted = session.execute(
        delete(ct).where(ct.c.id.in_(orphans)).execution_options(synchronize_session=False)
    ).rowcount or 0
    session.flush()
    refresh_sponsor_countries(session)
    return report


def _rebuild_register_signals(session: Session, now) -> Counter:
    """One signal per (canonical company, register source) from its linked records."""
    homepages = {k: cls.homepage_url for k, cls in available_sources().items()}

    routes: dict[int, list[tuple[str, str | None, Status]]] = defaultdict(list)
    for rid, route, rating, status in session.execute(
        select(Licence.company_id, Licence.visa_route, Licence.rating, Licence.status)
    ):
        routes[rid].append((route, rating, status))

    agg: dict[tuple[int, str, str], dict] = {}
    for cid, rid, source, country, status, city, reg_id, last_seen, url in session.execute(
        select(CompanySourceLink.company_id, Company.id, Company.source, Company.country,
               Company.status, Company.city, Company.registration_id, Company.last_seen,
               Company.source_url)
        .join(Company, Company.id == CompanySourceLink.source_company_id)
    ):
        key = (cid, source, country)
        a = agg.setdefault(key, {
            "active": 0, "records": 0, "routes": set(), "all_routes": set(), "ratings": set(),
            "locations": set(), "registration_ids": set(), "last_updated": last_seen, "url": url,
        })
        a["records"] += 1
        a["last_updated"] = max(a["last_updated"], last_seen)
        record_active = status is Status.active
        a["active"] += record_active
        if city:
            a["locations"].add(city)
        if reg_id:
            a["registration_ids"].add(reg_id)
        for route, rating, lstatus in routes.get(rid, ()):
            a["all_routes"].add(route)
            if record_active and lstatus is Status.active:
                a["routes"].add(route)
                if rating:
                    a["ratings"].add(rating)

    rows, counts = [], Counter()
    for (cid, source, country), a in agg.items():
        details = {
            "records": a["records"],
            "active_records": a["active"],
            "routes": sorted(a["routes"] or a["all_routes"]),
        }
        if a["ratings"]:
            details["ratings"] = sorted(a["ratings"])
        if a["locations"]:
            details["locations"] = sorted(a["locations"])[:MAX_DETAIL_ITEMS]
        if a["registration_ids"]:
            details["registration_ids"] = sorted(a["registration_ids"])[:MAX_DETAIL_ITEMS]
        src = signal_source(source)
        rows.append({
            "company_id": cid, "source": src, "country": country, "can_sponsor": a["active"] > 0,
            "year": 0, "details": details, "source_url": homepages.get(source, a["url"]),
            "last_updated": a["last_updated"],
        })
        counts[src] += 1
    if rows:
        session.execute(insert(SponsorshipSignal.__table__), rows)
    return counts
