"""Company endpoints (v2): the directory listing, one company's full view, and its US trend.

A company here is a *canonical* company (app.entities): one real-world employer gathering signals
from every source. Name search and the register-level filters (location, visa route) go through the
company's linked register records, so they reuse the register's search index (app.search) instead
of a second index. Seed companies are few (~600), so their names, aliases and USCIS filing names
are matched with a plain substring scan.
"""

import csv
import io
import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import ColumnElement, Select, case, false, func, or_, select, union
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.deps import SessionDep, parse_country
from app.entities.mapping import signal_source
from app.entities.seeds import SEGMENTS
from app.models import (
    CanonicalCompany,
    Company,
    CompanyAlias,
    CompanyList,
    CompanySourceLink,
    Job,
    Licence,
    SponsorshipSignal,
    Status,
    USCISPetitioner,
    USCISPetitionerYear,
)
from app.search import escape_like, normalise_term, record_ids
from app.us.uscis import HUB_URL
from app.us.uscis import SOURCE as US_SOURCE

router = APIRouter(tags=["companies"])

MAX_LOCATIONS = 5
MAX_RECORDS = 100
Signal = SponsorshipSignal


def _not_found(company_id: int) -> HTTPException:
    return HTTPException(404, f"no company with id {company_id}")


def latest_us_year(session: Session) -> int | None:
    return session.scalar(
        select(func.max(Signal.year)).where(Signal.country == "US", Signal.source == US_SOURCE)
    )


def _name_matches(dialect: str, q: str):
    """Ids of companies whose name, alias, register name or USCIS filing name contains q."""
    like = f"%{escape_like(q)}%"
    register = record_ids(dialect, q, None)
    # Seed companies are exactly the ones on a curated list. Walking the small list table and
    # looking each name up by id keeps the planner from scanning all ~140k companies.
    seed_name = (
        select(CanonicalCompany.canonical_name)
        .where(CanonicalCompany.id == CompanyList.company_id)
        .scalar_subquery()
    )
    return union(
        select(CompanySourceLink.company_id).where(CompanySourceLink.source_company_id.in_(register)),
        select(CompanyList.company_id).where(seed_name.ilike(like, escape="\\")),
        select(CompanyAlias.company_id).where(CompanyAlias.alias.ilike(like, escape="\\")),
        select(USCISPetitioner.company_id).where(USCISPetitioner.name.ilike(like, escape="\\")),
    )


def _record_matches(dialect: str, location: str | None, visa_route: str | None, active_only: bool):
    """Ids of companies with a register record in `location` holding `visa_route`, or None."""
    in_location = record_ids(dialect, None, location)
    if in_location is None and not visa_route:
        return None
    stmt = select(CompanySourceLink.company_id)
    conds = []
    if in_location is not None:
        conds.append(CompanySourceLink.source_company_id.in_(in_location))
    if visa_route:
        stmt = stmt.join(Licence, Licence.company_id == CompanySourceLink.source_company_id)
        conds.append(Licence.visa_route == visa_route)
        if active_only:
            # Ingestion removes a record's licences along with it, so an active licence already
            # means an active record: no join to companies needed.
            conds.append(Licence.status == Status.active)
    elif active_only:
        stmt = stmt.join(Company, Company.id == CompanySourceLink.source_company_id)
        conds.append(Company.status == Status.active)
    return stmt.where(*conds)


def _us_volume(s: Signal) -> schemas.USVolume:
    return schemas.USVolume(
        year=s.year, approvals_new=s.approvals_new or 0, approvals_total=s.approvals_total or 0,
        denials_total=s.denials_total or 0,
    )


def _lists_of(session: Session, ids: list[int]) -> dict[int, list[str]]:
    out: dict[int, list[str]] = defaultdict(list)
    if ids:
        for cid, key in session.execute(
            select(CompanyList.company_id, CompanyList.list_key)
            .where(CompanyList.company_id.in_(ids))
            .order_by(CompanyList.list_key)
        ):
            out[cid].append(key)
    return out


def _open_roles(session: Session, ids: list[int], chunk: int = 1000) -> dict[int, int]:
    out: dict[int, int] = {}
    for i in range(0, len(ids), chunk):
        out.update(session.execute(
            select(Job.company_id, func.count()).where(Job.company_id.in_(ids[i:i + chunk]))
            .group_by(Job.company_id)
        ).all())
    return out


def _countries(c: CanonicalCompany) -> list[str]:
    return c.sponsor_countries.split(",") if c.sponsor_countries else []


def _routes(signals: list[Signal]) -> list[str]:
    return sorted({r for s in signals if s.source != US_SOURCE and s.can_sponsor
                   for r in (s.details or {}).get("routes", [])})


def _locations(signals: list[Signal]) -> list[str]:
    places = {p for s in signals if s.source != US_SOURCE for p in (s.details or {}).get("locations", [])}
    return sorted(places)[:MAX_LOCATIONS]


# -- GET /companies ------------------------------------------------------------------------------


@dataclass
class ListQuery:
    """The directory filters and sort, shared by GET /companies and GET /companies.csv."""

    q: str | None
    countries: list[str]
    is_tech: bool | None
    segment: str | None
    sector: str | None
    list_: str | None
    min_us_approvals: int | None
    us_year: int | None
    location: str | None
    visa_route: str | None
    status: str
    scope: str
    sort: str


def list_query(
    q: Annotated[
        str | None,
        Query(max_length=100, description="Name search (substring): company, alias, register or "
                                          "USCIS filing name"),
    ] = None,
    country: Annotated[
        list[str] | None,
        Query(description="ISO code(s) where the company can sponsor now; repeat for all of them"),
    ] = None,
    is_tech: bool | None = None,
    segment: Annotated[
        Literal["tech", "software", "hardware", "it_services", "fintech"] | None,
        Query(description="tech: every tech company; or one tech segment"),
    ] = None,
    sector: Annotated[
        str | None, Query(max_length=64, description="Exact sector, e.g. 'Health Care' (well-known companies)")
    ] = None,
    list_: Annotated[
        Literal["sp500", "tech"] | None, Query(alias="list", description="Curated list membership")
    ] = None,
    min_us_approvals: Annotated[
        int | None,
        Query(ge=0, description="Minimum US new-employment H-1B approvals in us_year"),
    ] = None,
    us_year: Annotated[
        int | None,
        Query(ge=2000, le=2100, description="US fiscal year; default the latest in the data"),
    ] = None,
    location: Annotated[
        str | None, Query(max_length=100, description="Register city or region substring")
    ] = None,
    visa_route: Annotated[
        str | None, Query(max_length=128, description="Exact register route name")
    ] = None,
    status: Literal["active", "inactive", "all"] = "active",
    scope: Annotated[
        Literal["all", "notable"],
        Query(description="notable: well-known companies only (the S&P 500 and the curated tech "
                          "list). all: every employer on a register."),
    ] = "all",
    sort: Annotated[
        Literal["relevance", "name", "us_approvals", "roles"],
        Query(description="relevance: names starting with q first, then curated-list companies, "
                          "then name. us_approvals: most US new-employment approvals first. "
                          "roles: most open roles that don't rule out sponsorship first."),
    ] = "relevance",
) -> ListQuery:
    countries = [cc for c in country or [] if (cc := parse_country(c)) is not None]
    return ListQuery(normalise_term(q), countries, is_tech, segment, sector, list_, min_us_approvals,
                     us_year, location, visa_route, status, scope, sort)


ListQueryDep = Annotated[ListQuery, Depends(list_query)]


def _filtered(session: Session, f: ListQuery) -> tuple[Select, list[ColumnElement[bool]], int | None]:
    """The sorted company query for `f`, its WHERE conditions (for counting) and the US year."""
    dialect = session.get_bind().dialect.name
    q = f.q
    year = f.us_year if f.us_year is not None else latest_us_year(session)

    conds: list[ColumnElement[bool]] = []
    if q:
        conds.append(CanonicalCompany.id.in_(_name_matches(dialect, q)))
    for cc in dict.fromkeys(f.countries):  # validated 2-letter codes, so no LIKE escaping needed
        conds.append(CanonicalCompany.sponsor_countries.like(f"%{cc}%"))
    if f.scope == "notable":
        conds.append(CanonicalCompany.seed_key.is_not(None))
    if f.is_tech is not None:
        conds.append(CanonicalCompany.is_tech.is_(f.is_tech))
    if f.segment == "tech":
        conds.append(CanonicalCompany.is_tech.is_(True))
    elif f.segment is not None:
        conds.append(CanonicalCompany.tech_segment == f.segment)
    if f.sector:
        conds.append(CanonicalCompany.sector == f.sector)
    if f.list_ is not None:
        conds.append(CanonicalCompany.id.in_(
            select(CompanyList.company_id).where(CompanyList.list_key == f.list_)
        ))
    if f.min_us_approvals is not None:
        conds.append(
            CanonicalCompany.id.in_(
                select(Signal.company_id).where(
                    Signal.country == "US", Signal.source == US_SOURCE, Signal.year == year,
                    Signal.approvals_new >= f.min_us_approvals,
                )
            )
            if year is not None else false()
        )
    if (records := _record_matches(dialect, f.location, f.visa_route, f.status == "active")) is not None:
        conds.append(CanonicalCompany.id.in_(records))
    if f.status == "active":
        conds.append(CanonicalCompany.sponsor_countries != "")
    elif f.status == "inactive":
        conds.append(CanonicalCompany.sponsor_countries == "")

    stmt = select(CanonicalCompany).where(*conds)
    by_name = [CanonicalCompany.name_key, CanonicalCompany.id]
    if f.sort == "us_approvals":
        us = (
            select(Signal.company_id, Signal.approvals_new)
            .where(Signal.country == "US", Signal.source == US_SOURCE, Signal.year == year)
            .subquery()
        )
        stmt = stmt.outerjoin(us, us.c.company_id == CanonicalCompany.id)
        order = [func.coalesce(us.c.approvals_new, -1).desc(), *by_name]
    elif f.sort == "roles":
        # Roles whose posting doesn't rule sponsorship out (SpaceX's US-persons-only roles don't count).
        roles = (select(Job.company_id, func.count().label("n"))
                 .where(or_(Job.sponsorship.is_(None), Job.sponsorship != "not_offered"))
                 .group_by(Job.company_id).subquery())
        stmt = stmt.outerjoin(roles, roles.c.company_id == CanonicalCompany.id)
        order = [func.coalesce(roles.c.n, 0).desc(), *by_name]
    elif f.sort == "name":
        order = by_name
    else:
        seeded_first = case((CanonicalCompany.seed_key.is_(None), 1), else_=0)
        order = [seeded_first, *by_name]
        if q:
            starts = func.lower(CanonicalCompany.canonical_name).like(
                f"{escape_like(q.lower())}%", escape="\\"
            )
            order.insert(0, case((starts, 0), else_=1))
    return stmt.order_by(*order), conds, year


def _count(session: Session, conds: list[ColumnElement[bool]]) -> int:
    # A separate count, not a window count over the page query: the window would stop the database
    # from keeping only the top rows while sorting, which is slower for broad filters.
    return session.scalar(select(func.count()).select_from(CanonicalCompany).where(*conds)) or 0


def _summaries(session: Session, companies: list[CanonicalCompany], year: int | None,
               chunk: int = 1000) -> list[schemas.CompanySummary]:
    ids = [c.id for c in companies]
    signals: dict[int, list[Signal]] = defaultdict(list)
    for i in range(0, len(ids), chunk):  # keeps IN lists well under driver parameter limits
        for s in session.scalars(select(Signal).where(Signal.company_id.in_(ids[i:i + chunk]))):
            signals[s.company_id].append(s)
    lists: dict[int, list[str]] = defaultdict(list)
    for i in range(0, len(ids), chunk):
        lists.update(_lists_of(session, ids[i:i + chunk]))
    roles = _open_roles(session, ids, chunk)

    items = []
    for c in companies:
        sigs = signals[c.id]
        us_signal = next((s for s in sigs if s.source == US_SOURCE and s.year == year), None)
        countries_now = _countries(c)
        items.append(schemas.CompanySummary(
            id=c.id, name=c.canonical_name, hq_country=c.hq_country, hq_region=c.hq_region,
            is_tech=c.is_tech, segment=c.tech_segment, sector=c.sector, lists=lists[c.id],
            status="active" if countries_now else "inactive",
            countries=countries_now, locations=_locations(sigs), routes=_routes(sigs),
            us=_us_volume(us_signal) if us_signal is not None else None,
            careers_url=c.careers_url, open_roles=roles.get(c.id, 0),
        ))
    return items


@router.get("/companies", response_model=schemas.CompanyListPage)
def list_companies(
    session: SessionDep,
    f: ListQueryDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
):
    """Companies that can sponsor work visas, merged across countries. Not a job board."""
    stmt, conds, year = _filtered(session, f)
    total = _count(session, conds)
    companies = list(session.scalars(stmt.limit(page_size).offset((page - 1) * page_size))) if total else []
    return schemas.CompanyListPage(
        items=_summaries(session, companies, year), total=total, page=page, page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0, us_year=year,
    )


# -- GET /companies.csv --------------------------------------------------------------------------

MAX_EXPORT = 10_000
CSV_COLUMNS = [
    "name", "sponsors_in", "us_new_hires", "us_fiscal_year", "visa_routes", "locations",
    "hq_country", "tech_segment", "sector", "lists", "website", "careers_url", "landfall_id",
]


def _cell(value: object) -> str:
    """Spreadsheets run cells starting with = + - @ as formulas: quote those (CSV injection)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@router.get("/companies.csv", response_class=Response,
            responses={200: {"content": {"text/csv": {}}}})
def export_companies(
    request: Request, session: SessionDep, f: ListQueryDep,
    limit: Annotated[int | None, Query(ge=1, le=MAX_EXPORT, description="Most rows to return")] = None,
):
    """The /companies results (same filters and sort) as CSV: with a personal API key, up to 500
    rows (Pro: 10,000); the website applies each account's limit itself.

    X-Total-Count is the number of matches; when the file holds fewer, X-Truncated is "true".
    """
    settings = request.app.state.settings
    cap = MAX_EXPORT
    if getattr(request.state, "caller", "open") == "key":  # a personal key: its owner's plan decides
        from app.plans import plan_for

        cap = min(MAX_EXPORT, plan_for(session, request.state.key_user_id, settings).limits.csv_rows)
    rows = min(limit or cap, cap)
    stmt, conds, year = _filtered(session, f)
    total = _count(session, conds)
    companies = list(session.scalars(stmt.limit(rows))) if total else []
    websites = {c.id: c.website for c in companies}
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(CSV_COLUMNS)
    for s in _summaries(session, companies, year):
        w.writerow([_cell(v) for v in (
            s.name, ";".join(s.countries), s.us.approvals_new if s.us else "", year if s.us else "",
            ";".join(s.routes), ";".join(s.locations), s.hq_country, s.segment, s.sector,
            ";".join(s.lists), websites[s.id], s.careers_url, s.id,
        )])
    return Response(
        "\ufeff" + out.getvalue(),  # BOM: Excel then reads the file as UTF-8
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="landfall-companies.csv"',
            "X-Total-Count": str(total),
            "X-Truncated": "true" if total > rows else "false",
            "Access-Control-Expose-Headers": "X-Total-Count, X-Truncated",
        },
    )


# -- GET /companies/{id} -------------------------------------------------------------------------


def _presence(signals: list[Signal]) -> list[schemas.CountryPresence]:
    out = []
    for s in signals:
        if s.source == US_SOURCE:
            continue
        d = s.details or {}
        out.append(schemas.CountryPresence(
            country=s.country, source=s.source, can_sponsor=s.can_sponsor,
            routes=d.get("routes", []), ratings=d.get("ratings", []),
            locations=d.get("locations", []), registration_ids=d.get("registration_ids", []),
            records=d.get("records"), active_records=d.get("active_records"),
            source_url=s.source_url, last_updated=s.last_updated,
        ))
    us = [s for s in signals if s.source == US_SOURCE]
    if us:
        out.append(schemas.CountryPresence(
            country="US", source=US_SOURCE, can_sponsor=any(s.can_sponsor for s in us),
            routes=["H-1B"], ratings=[], locations=[], registration_ids=[], records=None,
            active_records=None, source_url=HUB_URL, last_updated=max(s.last_updated for s in us),
        ))
    return sorted(out, key=lambda p: (not p.can_sponsor, p.country, p.source))


def _records(session: Session, company_id: int) -> tuple[list[schemas.RegisterRecordOut], int]:
    linked = select(CompanySourceLink.source_company_id).where(
        CompanySourceLink.company_id == company_id
    )
    total = session.scalar(
        select(func.count()).select_from(Company).where(Company.id.in_(linked))
    ) or 0
    records = session.scalars(
        select(Company)
        .where(Company.id.in_(linked))
        .order_by(case((Company.status == Status.active, 0), else_=1), Company.country,
                  Company.name_key, Company.city_key, Company.id)
        .limit(MAX_RECORDS)
    ).all()
    licences: dict[int, list[Licence]] = defaultdict(list)
    if records:
        for lic in session.scalars(
            select(Licence)
            .where(Licence.company_id.in_([r.id for r in records]))
            .order_by(Licence.visa_route)
        ):
            licences[lic.company_id].append(lic)
    out = [
        schemas.RegisterRecordOut(
            id=r.id, source=signal_source(r.source), country=r.country, name=r.name, city=r.city,
            region=r.region, registration_id=r.registration_id, status=r.status.value,
            source_url=r.source_url, first_seen=r.first_seen, last_seen=r.last_seen,
            removed_at=r.removed_at,
            # Licences matching the record's own status: current routes, or the ones it had.
            licences=[schemas.LicenceOut.model_validate(lic)
                      for lic in licences[r.id] if lic.status == r.status],
        )
        for r in records
    ]
    return out, total


@router.get("/companies/{company_id}", response_model=schemas.CompanyDetail)
def get_company(company_id: int, session: SessionDep):
    """One company: where it can sponsor, what each source says, US volumes and register entries."""
    c = session.get(CanonicalCompany, company_id)
    if c is None:
        raise _not_found(company_id)
    signals = session.scalars(
        select(Signal).where(Signal.company_id == company_id).order_by(Signal.year)
    ).all()
    us_signals = [s for s in signals if s.source == US_SOURCE]
    us = None
    if us_signals:
        petitioners = session.scalars(
            select(USCISPetitioner)
            .where(USCISPetitioner.company_id == company_id)
            .order_by(USCISPetitioner.name)
        ).all()
        years = [_us_volume(s) for s in us_signals]
        us = schemas.USDetail(
            latest=years[-1], years=years,
            petitioners=[schemas.PetitionerOut.model_validate(p) for p in petitioners],
            source_url=HUB_URL, last_updated=max(s.last_updated for s in us_signals),
        )
    aliases = sorted(
        session.scalars(select(CompanyAlias.alias).where(CompanyAlias.company_id == company_id))
    )
    records, records_total = _records(session, company_id)
    countries_now = _countries(c)
    return schemas.CompanyDetail(
        id=c.id, name=c.canonical_name, hq_country=c.hq_country, hq_region=c.hq_region,
        is_tech=c.is_tech, segment=c.tech_segment, sector=c.sector, ticker=c.ticker, website=c.website,
        careers_url=c.careers_url, lists=_lists_of(session, [c.id])[c.id], aliases=aliases,
        status="active" if countries_now else "inactive", countries=_presence(signals), us=us,
        records=records, records_total=records_total, open_roles=_open_roles(session, [c.id]).get(c.id, 0),
    )


# -- GET /companies/{id}/trend -------------------------------------------------------------------


@router.get("/companies/{company_id}/trend", response_model=schemas.TrendOut)
def company_trend(
    company_id: int,
    session: SessionDep,
    by: Annotated[
        Literal["company", "petitioner"],
        Query(description="petitioner: also split each year by the exact USCIS filing name"),
    ] = "company",
):
    """US H-1B decisions per fiscal year (October to September), for charting.

    These are USCIS decisions on petitions, not filings or jobs. A dip can mean the company started
    filing under a name we don't know yet; ``by=petitioner`` shows which name the volume came from.
    """
    name = session.scalar(
        select(CanonicalCompany.canonical_name).where(CanonicalCompany.id == company_id)
    )
    if name is None:
        raise _not_found(company_id)
    years = [
        _us_volume(s)
        for s in session.scalars(
            select(Signal)
            .where(Signal.company_id == company_id, Signal.source == US_SOURCE)
            .order_by(Signal.year)
        )
    ]
    by_petitioner = None
    if by == "petitioner":
        grouped: dict[str, list[schemas.USVolume]] = defaultdict(list)
        for pname, fy, new, total, denied in session.execute(
            select(USCISPetitioner.name, USCISPetitionerYear.fiscal_year,
                   USCISPetitionerYear.approvals_new, USCISPetitionerYear.approvals_total,
                   USCISPetitionerYear.denials_total)
            .join(USCISPetitionerYear, USCISPetitionerYear.petitioner_id == USCISPetitioner.id)
            .where(USCISPetitioner.company_id == company_id)
            .order_by(USCISPetitioner.name, USCISPetitionerYear.fiscal_year)
        ):
            grouped[pname].append(schemas.USVolume(
                year=fy, approvals_new=new, approvals_total=total, denials_total=denied
            ))
        by_petitioner = [schemas.PetitionerTrend(name=n, years=v) for n, v in grouped.items()]
    return schemas.TrendOut(
        company_id=company_id, name=name, source=US_SOURCE, source_url=HUB_URL, years=years,
        by_petitioner=by_petitioner,
    )


# -- GET /sectors --------------------------------------------------------------------------------


@router.get("/sectors", response_model=schemas.SectorsOut)
def sectors(session: SessionDep):
    """How many well-known companies that sponsor now are in each tech segment and sector."""
    base = [CanonicalCompany.seed_key.is_not(None), CanonicalCompany.sponsor_countries != ""]
    tech = session.scalar(select(func.count()).select_from(CanonicalCompany)
                          .where(*base, CanonicalCompany.is_tech.is_(True))) or 0
    segs = dict(session.execute(
        select(CanonicalCompany.tech_segment, func.count()).where(
            *base, CanonicalCompany.is_tech.is_(True), CanonicalCompany.tech_segment.is_not(None))
        .group_by(CanonicalCompany.tech_segment)).all())
    secs = session.execute(
        select(CanonicalCompany.sector, func.count()).where(*base, CanonicalCompany.sector.is_not(None))
        .group_by(CanonicalCompany.sector).order_by(func.count().desc(), CanonicalCompany.sector)).all()
    return schemas.SectorsOut(
        tech=tech,
        segments=[schemas.SectorCount(key=k, count=segs.get(k, 0)) for k in SEGMENTS],
        sectors=[schemas.SectorCount(key=name, count=n) for name, n in secs],
    )


# -- GET /sitemap/companies ----------------------------------------------------------------------

MAX_SITEMAP = 50_000  # the sitemap protocol's per-file limit


@router.get("/sitemap/companies", response_model=list[schemas.SitemapCompany])
def sitemap_companies(session: SessionDep):
    """Company pages worth indexing: well-known companies and anyone sponsoring in 2+ countries,
    as long as they can sponsor now. The ~140k single-register small employers are left out:
    their pages are thin, and a sitemap full of them would dilute the useful ones."""
    rows = session.execute(
        select(CanonicalCompany.id, CanonicalCompany.canonical_name, CanonicalCompany.updated_at)
        .where(CanonicalCompany.sponsor_countries != "",
               or_(CanonicalCompany.seed_key.is_not(None),
                   CanonicalCompany.sponsor_countries.like("%,%")))
        .order_by(CanonicalCompany.id)
        .limit(MAX_SITEMAP)
    ).all()
    return [schemas.SitemapCompany(id=i, name=n, updated_at=u) for i, n, u in rows]
