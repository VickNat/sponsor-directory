"""GET /new-sponsors: employers that newly became licensed to sponsor.

Built from the register change log (UK, NL, DK; the US H-1B data is yearly, so it has no daily
additions). A register record added in the window counts when its company:

- is still on the register (added then dropped again within the window doesn't count), and
- had no record in that country that was current when the window began. Otherwise it's an extra
  entry for an employer that could already sponsor there (a new branch, a renamed entity), not a
  new sponsor.

`status` tells first-time sponsors ("new") from ones that were listed before, dropped and are
back ("returning").
"""

from collections import defaultdict
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import or_, select

from app.api import schemas
from app.api.companies import _countries, _lists_of
from app.api.deps import SessionDep, parse_country
from app.models import (
    CanonicalCompany,
    ChangeEntity,
    ChangeEvent,
    ChangeKind,
    Company,
    CompanySourceLink,
    Licence,
    Status,
    utcnow,
)

router = APIRouter(tags=["companies"])


@router.get("/new-sponsors", response_model=schemas.NewSponsorsOut)
def new_sponsors(
    session: SessionDep,
    days: Annotated[int, Query(ge=1, le=90, description="Look back this many days")] = 7,
    country: str | None = None,
    limit: Annotated[int, Query(ge=0, le=500, description="Max companies in `others`")] = 100,
):
    since = utcnow() - timedelta(days=days)
    cc = parse_country(country)
    conds = [
        ChangeEvent.entity == ChangeEntity.company,
        ChangeEvent.kind.in_((ChangeKind.added, ChangeKind.readded)),
        ChangeEvent.occurred_at >= since,
        Company.status == Status.active,
    ]
    if cc is not None:
        conds.append(Company.country == cc)
    rows = session.execute(
        select(CompanySourceLink.company_id, Company.id, Company.country, ChangeEvent.kind,
               ChangeEvent.occurred_at)
        .join(Company, Company.id == ChangeEvent.company_id)
        .join(CompanySourceLink, CompanySourceLink.source_company_id == Company.id)
        .where(*conds)
    ).all()

    # (company, country) -> the records added in the window, and whether one came back.
    added: dict[tuple[int, str], dict] = {}
    for cid, rid, ctry, kind, at in rows:
        a = added.setdefault((cid, ctry), {"records": set(), "readded": False, "at": at})
        a["records"].add(rid)
        a["readded"] |= kind is ChangeKind.readded
        a["at"] = max(a["at"], at)
    if not added:
        return _out(since, days, cc, [], [], 0, limit)

    # Their other records in the same countries, to tell new sponsors from extra entries.
    cids = sorted({cid for cid, _ in added})
    window_records = {r for a in added.values() for r in a["records"]}
    current_before: set[tuple[int, str]] = set()
    listed_before: set[tuple[int, str]] = set()
    for cid, ctry, rid, first_seen, status, removed_at in session.execute(
        select(CompanySourceLink.company_id, Company.country, Company.id, Company.first_seen,
               Company.status, Company.removed_at)
        .join(Company, Company.id == CompanySourceLink.source_company_id)
        .where(CompanySourceLink.company_id.in_(cids), Company.first_seen < since,
               or_(*[Company.country == c for c in {c for _, c in added}]))
    ):
        if (cid, ctry) not in added or rid in window_records:
            continue
        listed_before.add((cid, ctry))
        if status is Status.active or (removed_at is not None and removed_at >= since):
            current_before.add((cid, ctry))

    routes: dict[int, set[str]] = defaultdict(set)
    for rid, route in session.execute(
        select(Licence.company_id, Licence.visa_route)
        .where(Licence.company_id.in_(window_records), Licence.status == Status.active)
    ):
        routes[rid].add(route)

    entries: dict[int, list[schemas.NewEntry]] = defaultdict(list)
    for (cid, ctry), a in added.items():
        if (cid, ctry) in current_before:
            continue
        returning = a["readded"] or (cid, ctry) in listed_before
        entries[cid].append(schemas.NewEntry(
            country=ctry, status="returning" if returning else "new", added_at=a["at"],
            routes=sorted({r for rid in a["records"] for r in routes[rid]}),
        ))
    if not entries:
        return _out(since, days, cc, [], [], 0, limit)

    companies = {c.id: c for c in session.scalars(
        select(CanonicalCompany).where(CanonicalCompany.id.in_(list(entries))))}
    lists = _lists_of(session, list(entries))

    def summary(cid: int) -> schemas.NewSponsor:
        c, es = companies[cid], sorted(entries[cid], key=lambda e: (e.added_at, e.country), reverse=True)
        return schemas.NewSponsor(
            id=c.id, name=c.canonical_name, hq_country=c.hq_country, is_tech=c.is_tech,
            segment=c.tech_segment, lists=lists[cid], countries=_countries(c), added=es,
            careers_url=c.careers_url,
        )

    items = sorted((summary(cid) for cid in entries),
                   key=lambda s: (-s.added[0].added_at.timestamp(), s.name.casefold()))
    notable = [s for s in items if s.lists]
    notable.sort(key=lambda s: (not s.is_tech, -s.added[0].added_at.timestamp(), s.name.casefold()))
    others = [s for s in items if not s.lists]
    return _out(since, days, cc, notable, others, len(items), limit)


def _out(since, days, cc, notable, others, total, limit) -> schemas.NewSponsorsOut:
    by_country: dict[str, int] = defaultdict(int)
    for s in notable + others:
        for e in s.added:
            by_country[e.country] += 1
    return schemas.NewSponsorsOut(
        since=since, days=days, country=cc, total=total, by_country=dict(sorted(by_country.items())),
        notable=notable, others=others[:limit], others_total=len(others), limit=limit,
    )
