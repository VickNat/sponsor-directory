"""GET /jobs: open roles at sponsoring companies, from their own public job boards (app/jobs).

`sponsorship` picks how strict to be:

- likely (default): the company is licensed to sponsor in the role's country (register or US H-1B
  data) and the posting doesn't say it won't sponsor. The register is the strong signal; most
  postings say nothing either way.
- offered: the posting itself says it sponsors visas.
- any: every role.
"""

import math
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import ColumnElement, and_, func, or_, select

from app.api import schemas
from app.api.deps import SessionDep, parse_country
from app.jobs.locations import ORDER
from app.jobs.sponsorship import NOT_OFFERED, OFFERED
from app.models import CanonicalCompany, Job, JobBoard, SponsorshipSignal
from app.search import escape_like, normalise_term

router = APIRouter(tags=["jobs"])
RoleType = Literal["software", "data", "infra", "hardware", "product", "design", "sales", "marketing", "business", "other"]
Level = Literal["intern", "entry", "mid", "senior", "lead"]
Company = CanonicalCompany


def _licensed(cc: str) -> ColumnElement[bool]:
    return and_(Job.countries.like(f"%{cc}%"), Company.sponsor_countries.like(f"%{cc}%"))


def job_conditions(
    *, q: str | None, country: str | None, segment: str | None, company: int | None, sponsorship: str,
    remote: bool, relocation: bool, since: datetime | None = None, role_type: str | None = None,
    level: str | None = None,
) -> list[ColumnElement[bool]]:
    conds: list[ColumnElement[bool]] = []
    if role_type:
        conds.append(Job.role_type == role_type)
    if level:
        conds.append(Job.level == level)
    if since is not None:
        conds.append(Job.first_seen > since)
    if q:
        like = f"%{escape_like(q)}%"
        conds.append(or_(Job.title.ilike(like, escape="\\"), Job.department.ilike(like, escape="\\"),
                         Company.canonical_name.ilike(like, escape="\\")))
    if country:
        conds.append(Job.countries.like(f"%{country}%"))
    if segment == "tech":
        conds.append(Company.is_tech.is_(True))
    elif segment:
        conds.append(Company.tech_segment == segment)
    if company is not None:
        conds.append(Job.company_id == company)
    if remote:
        conds.append(Job.workplace == "remote")
    if relocation:
        conds.append(Job.relocation.is_(True))
    if sponsorship == "offered":
        conds.append(Job.sponsorship == OFFERED)
    elif sponsorship == "likely":
        conds.append(or_(Job.sponsorship.is_(None), Job.sponsorship != NOT_OFFERED))
        conds.append(_licensed(country) if country else or_(*(_licensed(cc) for cc in ORDER)))
    return conds


def job_out(j: Job, c: CanonicalCompany) -> schemas.JobOut:
    countries = [x for x in j.countries.split(",") if x]
    sponsors = set(c.sponsor_countries.split(",")) if c.sponsor_countries else set()
    salary = (schemas.JobSalary(min=j.salary_min, max=j.salary_max, currency=j.salary_currency,
                                interval=j.salary_interval)
              if j.salary_min or j.salary_max else None)
    return schemas.JobOut(
        id=j.id, title=j.title, department=j.department, location=j.location, countries=countries,
        workplace=j.workplace, url=j.url, posted_at=j.posted_at, first_seen=j.first_seen, salary=salary,
        role_type=j.role_type, level=j.level,
        sponsorship=j.sponsorship, sponsorship_note=j.sponsorship_note, relocation=j.relocation,
        licensed_in=[x for x in countries if x in sponsors],
        company=schemas.JobCompany(id=c.id, name=c.canonical_name, is_tech=c.is_tech, segment=c.tech_segment),
    )


@router.get("/jobs", response_model=schemas.JobsPage)
def list_jobs(
    session: SessionDep,
    q: Annotated[str | None, Query(max_length=100, description="Title, team or company contains")] = None,
    country: Annotated[str | None, Query(description="GB, NL, DK or US")] = None,
    segment: Literal["tech", "software", "hardware", "it_services", "fintech"] | None = None,
    company: Annotated[int | None, Query(description="One company's roles (its id)")] = None,
    sponsorship: Literal["likely", "offered", "any"] = "likely",
    remote: bool = False,
    relocation: Annotated[bool, Query(description="The posting mentions relocation support")] = False,
    since: Annotated[datetime | None, Query(description="Only roles first seen after this time")] = None,
    role_type: Annotated[RoleType | None, Query(description="Kind of role, from the title")] = None,
    level: Annotated[Level | None, Query(description="Seniority, from the title")] = None,
    one_per_company: Annotated[bool, Query(description="Only each company's newest matching role")] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 25,
):
    """Open roles in the UK, Netherlands, Denmark and US, newest first. Apply on the company's site
    (`url`); a listing here doesn't promise sponsorship."""
    cc = parse_country(country)
    cc = cc if cc in ORDER else None
    args = dict(q=normalise_term(q), segment=segment, company=company, sponsorship=sponsorship,
                remote=remote, relocation=relocation, since=since, role_type=role_type, level=level)
    base = select(func.count()).select_from(Job).join(Company, Company.id == Job.company_id)

    conds = job_conditions(country=cc, **args)
    if one_per_company:  # the newest (highest id) matching role per company
        conds = [*conds, Job.id.in_(
            select(func.max(Job.id)).select_from(Job).join(Company, Company.id == Job.company_id)
            .where(*job_conditions(country=cc, **args)).group_by(Job.company_id)
        )]
    total = session.scalar(base.where(*conds)) or 0
    employers = (session.scalar(
        select(func.count(func.distinct(Job.company_id))).select_from(Job)
        .join(Company, Company.id == Job.company_id).where(*conds)
    ) or 0) if total else 0
    rows = session.execute(
        select(Job, Company).join(Company, Company.id == Job.company_id).where(*conds)
        .order_by(Job.posted_at.desc().nulls_last(), Job.id.desc())
        .limit(page_size).offset((page - 1) * page_size)
    ).all() if total else []
    # Per-country counts under every other filter, so the chips can say how many each would show.
    by_country = {c: session.scalar(base.where(*job_conditions(country=c, **args))) or 0 for c in ORDER}
    # And per sponsorship view, so the page can label all three options from this one response.
    totals = {mode: total if mode == sponsorship else
              session.scalar(base.where(*job_conditions(country=cc, **{**args, "sponsorship": mode}))) or 0
              for mode in ("likely", "offered", "any")}

    items = [job_out(j, c) for j, c in rows]
    return schemas.JobsPage(items=items, total=total, page=page, page_size=page_size,
                            pages=math.ceil(total / page_size) if total else 0, countries=by_country,
                            totals=totals, employers=employers)


@router.get("/sitemap/jobs", response_model=list[schemas.SitemapJob])
def sitemap_jobs(session: SessionDep):
    """Every open role, for the sitemap."""
    rows = session.execute(
        select(Job.id, Job.title, Company.canonical_name, Job.last_seen).join(Company, Company.id == Job.company_id)
        .order_by(Job.id)
    ).all()
    return [schemas.SitemapJob(id=i, title=t, company=n, last_seen=s) for i, t, n, s in rows]


ELSEWHERE_MAX = 40


@router.get("/jobs/elsewhere", response_model=list[schemas.CareersSite])
def careers_elsewhere(
    session: SessionDep,
    country: Annotated[str | None, Query(description="GB, NL, DK or US")] = None,
    segment: Literal["tech", "software", "hardware", "it_services", "fintech"] | None = None,
):
    """Sponsoring tech companies that list roles only on their own careers sites (Google, Amazon,
    Microsoft, Apple, Meta, Nvidia...): no public job-board API, so /jobs can't show their roles.
    Biggest US sponsors first."""
    from app.api.companies import latest_us_year
    from app.us.uscis import SOURCE as US_SOURCE

    cc = parse_country(country)
    cc = cc if cc in ORDER else None
    year = latest_us_year(session)
    hires = (
        select(SponsorshipSignal.company_id, SponsorshipSignal.approvals_new)
        .where(SponsorshipSignal.source == US_SOURCE, SponsorshipSignal.year == year).subquery()
    )
    conds = [
        Company.is_tech.is_(True), Company.seed_key.is_not(None), Company.careers_url.is_not(None),
        Company.sponsor_countries != "", Company.id.not_in(select(JobBoard.company_id)),
    ]
    if cc:
        conds.append(Company.sponsor_countries.like(f"%{cc}%"))
    if segment and segment != "tech":
        conds.append(Company.tech_segment == segment)
    rows = session.execute(
        select(Company, hires.c.approvals_new).outerjoin(hires, hires.c.company_id == Company.id).where(*conds)
        .order_by(func.coalesce(hires.c.approvals_new, -1).desc(), Company.name_key).limit(ELSEWHERE_MAX)
    ).all()
    return [schemas.CareersSite(id=c.id, name=c.canonical_name, segment=c.tech_segment, careers_url=c.careers_url,
                                countries=c.sponsor_countries.split(","), us_hires=n)
            for c, n in rows]


# After /jobs/elsewhere: a path segment that isn't a number must not reach this route.
@router.get("/jobs/{job_id}", response_model=schemas.JobDetail)
def get_job(job_id: int, request: Request, session: SessionDep):
    """One open role. 404 once it has left the employer's board. The description excerpt is for
    Landfall's own job pages: personal API keys get the listing details and link, not the text."""
    row = session.execute(
        select(Job, Company).join(Company, Company.id == Job.company_id).where(Job.id == job_id)
    ).first()
    if row is None:
        raise HTTPException(404, "no open role with that id (it may have been filled)")
    j, c = row
    own_site = getattr(request.state, "caller", "open") != "key"
    return schemas.JobDetail(**job_out(j, c).model_dump(), description=j.description if own_site else None,
                             last_seen=j.last_seen)
