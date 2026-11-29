import hmac
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Query, Request
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.deps import SessionDep, parse_country
from app.models import (
    ChangeEntity,
    ChangeEvent,
    ChangeKind,
    Company,
    CompanySourceLink,
    IngestionRun,
    Licence,
    RunStatus,
    Status,
    utcnow,
)
from app import scheduler as refresh
from app.sources import available_sources

router = APIRouter()


def _parse_since(value: str | None) -> datetime:
    """Accepts YYYY-MM-DD (midnight UTC) or an ISO datetime; defaults to 7 days ago."""
    if not value:
        return utcnow() - timedelta(days=7)
    try:
        if len(value) == 10:
            return datetime.combine(date.fromisoformat(value), time.min, tzinfo=timezone.utc)
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(422, "since must be YYYY-MM-DD or an ISO 8601 datetime") from None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


# -- stats ---------------------------------------------------------------------------------------


def _status_counts(rows) -> schemas.StatusCounts:
    counts = {s.value: n for s, n in rows}
    return schemas.StatusCounts(
        active=counts.get("active", 0), removed=counts.get("removed", 0), total=sum(counts.values())
    )


# Stats only change when an ingestion succeeds, so cache them per latest successful run.
_stats_cache: dict[str, object] = {"key": None, "value": None}


@router.get("/stats", response_model=schemas.StatsOut, tags=["directory"])
def stats(session: SessionDep):
    cache_key = (
        str(session.get_bind().url),
        session.scalar(select(func.max(IngestionRun.id)).where(IngestionRun.status == RunStatus.success)),
    )
    if _stats_cache["key"] == cache_key:
        return _stats_cache["value"]
    result = _compute_stats(session)
    _stats_cache.update(key=cache_key, value=result)
    return result


def _compute_stats(session: Session) -> schemas.StatsOut:
    companies = _status_counts(
        session.execute(select(Company.status, func.count()).group_by(Company.status))
    )
    licences = _status_counts(
        session.execute(select(Licence.status, func.count()).group_by(Licence.status))
    )
    per_country: dict[str, dict[str, int]] = {}
    for cc, st, n in session.execute(
        select(Company.country, Company.status, func.count()).group_by(Company.country, Company.status)
    ):
        per_country.setdefault(cc, {})[st.value] = n
    by_country = [
        schemas.CountryStats(
            country=cc, active=v.get("active", 0), removed=v.get("removed", 0), total=sum(v.values())
        )
        for cc, v in sorted(per_country.items())
    ]
    route_rows = session.execute(
        select(Company.country, Licence.visa_route, func.count(distinct(Licence.company_id)))
        .join(Company, Company.id == Licence.company_id)
        .where(Licence.status == Status.active, Company.status == Status.active)
        .group_by(Company.country, Licence.visa_route)
        .order_by(Company.country, func.count(distinct(Licence.company_id)).desc())
    )
    by_route = [schemas.RouteStats(country=cc, visa_route=r, companies=n) for cc, r, n in route_rows]
    return schemas.StatsOut(
        companies=companies, licences=licences, by_country=by_country, by_visa_route=by_route
    )


# -- changes -------------------------------------------------------------------------------------


@router.get("/changes", response_model=schemas.ChangesOut, tags=["directory"])
def changes(
    session: SessionDep,
    since: Annotated[
        str | None, Query(description="YYYY-MM-DD or ISO datetime; default 7 days ago")
    ] = None,
    country: str | None = None,
    entity: Literal["company", "licence"] = "company",
    limit: Annotated[int, Query(ge=0, le=1000, description="Max items per list")] = 100,
):
    """Additions and removals detected by ingestion since a date.

    ``entity=company``: companies that appeared on / left the register. ``entity=licence``: routes
    added to / dropped from companies that stayed listed. Re-additions count as additions.
    """
    since_dt = _parse_since(since)
    base = [ChangeEvent.occurred_at >= since_dt, ChangeEvent.entity == ChangeEntity(entity)]
    if (cc := parse_country(country)) is not None:
        base.append(Company.country == cc)

    added_kinds = (ChangeKind.added, ChangeKind.readded)
    counts = dict(
        session.execute(
            select(ChangeEvent.kind, func.count())
            .join(Company, Company.id == ChangeEvent.company_id)
            .where(*base)
            .group_by(ChangeEvent.kind)
        ).all()
    )

    def events(kinds) -> list[schemas.ChangeOut]:
        rows = session.execute(
            select(ChangeEvent, Company, CompanySourceLink.company_id)
            .join(Company, Company.id == ChangeEvent.company_id)
            .outerjoin(CompanySourceLink, CompanySourceLink.source_company_id == Company.id)
            .where(*base, ChangeEvent.kind.in_(kinds))
            .order_by(ChangeEvent.occurred_at.desc(), Company.name_key)
            .limit(limit)
        ).all()
        return [
            schemas.ChangeOut(
                kind=e.kind.value, entity=e.entity.value, visa_route=e.visa_route,
                occurred_at=e.occurred_at,
                company=schemas.CompanyRef.model_validate(c).model_copy(update={"canonical_id": cid}),
            )
            for e, c, cid in rows
        ]

    return schemas.ChangesOut(
        since=since_dt,
        entity=entity,
        counts=schemas.ChangeCounts(
            added=sum(counts.get(k, 0) for k in added_kinds),
            removed=counts.get(ChangeKind.removed, 0),
        ),
        added=events(added_kinds),
        removed=events((ChangeKind.removed,)),
        limit=limit,
    )


# -- ingestion health ----------------------------------------------------------------------------


@router.get("/health/ingestion", response_model=schemas.IngestionHealthOut, tags=["ops"])
def ingestion_health(session: SessionDep, request: Request):
    out = []
    for key, cls in sorted(available_sources().items()):
        def latest(*extra):
            return session.scalar(
                select(IngestionRun)
                .where(IngestionRun.source == key, *extra)
                .order_by(IngestionRun.started_at.desc(), IngestionRun.id.desc())
                .limit(1)
            )

        last_run = latest()
        last_success = latest(IngestionRun.status == RunStatus.success)
        healthy = last_run is not None and (
            last_run.status is RunStatus.success
            or (last_run.status is RunStatus.running and last_success is not None)
        )
        out.append(
            schemas.SourceHealth(
                source=key, country=cls.country, display_name=cls.display_name,
                homepage_url=cls.homepage_url, healthy=healthy,
                last_run=schemas.RunOut.model_validate(last_run) if last_run else None,
                last_success=schemas.RunOut.model_validate(last_success) if last_success else None,
            )
        )
    scheduler = request.app.state.scheduler
    job = scheduler.get_job("daily-refresh") if scheduler is not None else None
    return schemas.IngestionHealthOut(
        sources=out,
        scheduler=schemas.SchedulerOut(
            enabled=scheduler is not None and scheduler.running,
            next_refresh_at=job.next_run_time if job is not None else None,
        ),
    )


@router.get("/sources", response_model=list[schemas.SourceOut])
def sources(session: SessionDep):
    """Each register and how fresh it is. Cacheable, unlike /health/ingestion (an ops endpoint)."""
    out = []
    for key, cls in sorted(available_sources().items()):
        ok = session.scalar(
            select(IngestionRun)
            .where(IngestionRun.source == key, IngestionRun.status == RunStatus.success)
            .order_by(IngestionRun.started_at.desc(), IngestionRun.id.desc())
            .limit(1)
        )
        out.append(schemas.SourceOut(
            source=key, country=cls.country, display_name=cls.display_name, homepage_url=cls.homepage_url,
            published_at=ok.source_published_at if ok else None,
            checked_at=(ok.finished_at or ok.started_at) if ok else None,
        ))
    return out


@router.post("/refresh", status_code=202, response_model=schemas.RefreshOut, tags=["ops"])
def trigger_refresh(
    session: SessionDep,
    request: Request,
    source: Annotated[str | None, Query(description="Source key; default: all sources")] = None,
    x_refresh_token: Annotated[str | None, Header()] = None,
):
    """Start a refresh in the background. Poll GET /health/ingestion for the outcome."""
    settings = request.app.state.settings
    if not settings.manual_refresh_enabled:
        raise HTTPException(
            501,
            "Manual refresh is disabled on this deployment (serverless). The data refreshes "
            "daily via a scheduled job; trigger that job instead.",
        )
    if settings.refresh_token and not hmac.compare_digest(
        (x_refresh_token or "").encode(), settings.refresh_token.encode()
    ):
        raise HTTPException(401, "missing or invalid X-Refresh-Token")
    sources = available_sources()
    if source is not None and source not in sources:
        raise HTTPException(404, f"unknown source {source!r}; available: {', '.join(sorted(sources))}")
    keys = [source] if source else sorted(sources)

    # A run may be in flight in another process (e.g. the CLI); ingestion would refuse it anyway.
    stale_before = utcnow() - timedelta(minutes=settings.ingest_stale_after_minutes)
    running = session.scalar(
        select(IngestionRun)
        .where(IngestionRun.status == RunStatus.running, IngestionRun.started_at > stale_before)
        .limit(1)
    )
    if running is not None:
        raise HTTPException(409, f"run {running.id} ({running.source}) is already in progress")
    try:
        refresh.start_manual_refresh(keys)
    except refresh.RefreshBusy as exc:
        raise HTTPException(409, str(exc)) from None
    return schemas.RefreshOut(status="started", sources=keys, poll="/health/ingestion")


@router.get("/health", tags=["ops"])
def health(session: SessionDep):
    session.execute(select(1))
    return {"status": "ok"}

