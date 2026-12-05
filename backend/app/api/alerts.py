"""Job alerts (saved /jobs searches) and the "New for you" inbox.

A role is new for an alert when it was first seen after the alert's seen_at, and new for a watched
company after that watch's seen_at; looking at a group moves its seen_at to now. Roles the user
marked "Not interested" never count. Each alert also has a private RSS feed (its token is the only
key), which keeps working without a session.
"""

import secrets
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.auth import UserDep
from app.api.deps import SessionDep, parse_country
from app.api.jobs import job_conditions, job_out
from app.jobs.locations import ORDER
from app.jobs.roles import LEVELS, ROLE_TYPES
from app.models import CanonicalCompany, HiddenJob, Job, JobAlert, WatchedCompany, utcnow
from app.plans import plan_for
from app.search import normalise_term

router = APIRouter(tags=["alerts"])
PREVIEW = 5
FEED_SIZE = 50

COUNTRY_LABEL = {"GB": "UK", "NL": "Netherlands", "DK": "Denmark", "US": "US"}
SEGMENT_LABEL = {"tech": "Tech", "software": "Software & internet", "hardware": "Hardware & chips",
                 "it_services": "IT services", "fintech": "Fintech"}
SPONSOR_LABEL = {"likely": "Can sponsor", "offered": "Says it sponsors", "any": "All roles"}


def alert_label(a: JobAlert) -> str:
    parts = [f"“{a.q}”" if a.q else None, ROLE_TYPES.get(a.role_type or ""), LEVELS.get(a.level or ""),
             COUNTRY_LABEL.get(a.country or "", "Anywhere"),
             SEGMENT_LABEL.get(a.segment or ""), "Remote" if a.remote else None,
             "Relocation" if a.relocation else None, SPONSOR_LABEL[a.sponsorship]]
    return " · ".join(p for p in parts if p)


def alert_conditions(a: JobAlert, since: datetime | None = None) -> list[ColumnElement[bool]]:
    return job_conditions(q=a.q, country=a.country, segment=a.segment, company=None, sponsorship=a.sponsorship,
                          remote=a.remote, relocation=a.relocation, since=since, role_type=a.role_type, level=a.level)


def _not_hidden(user_id: str) -> ColumnElement[bool]:
    return Job.id.not_in(select(HiddenJob.job_id).where(HiddenJob.user_id == user_id))


def _count(session: Session, conds) -> int:
    q = select(func.count()).select_from(Job).join(CanonicalCompany, CanonicalCompany.id == Job.company_id)
    return session.scalar(q.where(*conds)) or 0


def _newest(session: Session, conds, limit: int) -> list[schemas.JobOut]:
    rows = session.execute(
        select(Job, CanonicalCompany).join(CanonicalCompany, CanonicalCompany.id == Job.company_id)
        .where(*conds).order_by(Job.first_seen.desc(), Job.id.desc()).limit(limit)
    ).all()
    return [job_out(j, c) for j, c in rows]


def new_for_alert(session: Session, a: JobAlert, since: datetime | None = None) -> list[ColumnElement[bool]]:
    return [*alert_conditions(a, since or a.seen_at), _not_hidden(a.user_id)]


def _out(session: Session, a: JobAlert, new: int | None = None) -> schemas.AlertOut:
    return schemas.AlertOut(
        id=a.id, q=a.q, country=a.country, segment=a.segment, sponsorship=a.sponsorship, remote=a.remote,
        relocation=a.relocation, role_type=a.role_type, level=a.level, label=alert_label(a), email=a.email, token=a.token, seen_at=a.seen_at,
        created_at=a.created_at, new=_count(session, new_for_alert(session, a)) if new is None else new,
    )


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


def _owned(session: Session, user_id: str, alert_id: int) -> JobAlert:
    a = session.get(JobAlert, alert_id)
    if a is None or a.user_id != user_id:
        raise HTTPException(404, "not one of your alerts")
    return a


def _alerts(session: Session, user_id: str) -> list[JobAlert]:
    return list(session.scalars(select(JobAlert).where(JobAlert.user_id == user_id).order_by(JobAlert.created_at.desc())))


# -- alerts --------------------------------------------------------------------------------------


@router.get("/me/alerts", response_model=list[schemas.AlertOut])
def list_alerts(user: UserDep, session: SessionDep, response: Response):
    _private(response)
    return [_out(session, a) for a in _alerts(session, user.id)]


@router.post("/me/alerts", response_model=schemas.AlertOut)
def create_alert(body: schemas.AlertFilters, request: Request, user: UserDep, session: SessionDep, response: Response):
    """Save a search as an alert (Free: 3, Pro: 20). The same search twice returns the existing alert."""
    _private(response)
    plan = plan_for(session, user.id, request.app.state.settings)
    cc = parse_country(body.country)
    f = dict(q=normalise_term(body.q) or None, country=cc if cc in ORDER else None, segment=body.segment,
             sponsorship=body.sponsorship, remote=body.remote, relocation=body.relocation, role_type=body.role_type,
             level=body.level)
    mine = _alerts(session, user.id)
    def same(a: JobAlert) -> bool:
        return (a.q or "").lower() == (f["q"] or "").lower() and all(
            getattr(a, k) == v for k, v in f.items() if k != "q")

    for a in mine:
        if same(a):
            return _out(session, a)
    if len(mine) >= plan.limits.alerts:
        more = "" if plan.plan == "pro" else " Pro has 20."
        raise HTTPException(409, f"Your plan has {plan.limits.alerts} alerts. Delete one to add another.{more}")
    email = "daily" if plan.limits.daily_email else "weekly"
    a = JobAlert(user_id=user.id, token=secrets.token_urlsafe(24), seen_at=utcnow(), email=email, **f)
    session.add(a)
    session.commit()
    return _out(session, a, new=0)


@router.patch("/me/alerts/{alert_id}", response_model=schemas.AlertOut)
def update_alert(alert_id: int, body: schemas.AlertUpdate, request: Request, user: UserDep, session: SessionDep,
                 response: Response):
    _private(response)
    a = _owned(session, user.id, alert_id)
    if body.email == "daily" and not plan_for(session, user.id, request.app.state.settings).limits.daily_email:
        raise HTTPException(403, "Daily emails are part of Pro. Free alerts email weekly.")
    if body.email is not None:
        a.email = body.email
    session.commit()
    return _out(session, a)


@router.delete("/me/alerts/{alert_id}", status_code=204)
def delete_alert(alert_id: int, user: UserDep, session: SessionDep):
    session.delete(_owned(session, user.id, alert_id))
    session.commit()
    return Response(status_code=204)


# -- inbox ---------------------------------------------------------------------------------------


def _watched_new(user_id: str, w: WatchedCompany) -> list[ColumnElement[bool]]:
    return [Job.company_id == w.company_id, Job.first_seen > (w.seen_at or w.created_at), _not_hidden(user_id)]


@router.get("/me/inbox", response_model=schemas.InboxOut)
def inbox(user: UserDep, session: SessionDep, response: Response):
    """Everything new for the user: per alert and per watched company, a count and the newest few."""
    _private(response)
    alerts = []
    for a in _alerts(session, user.id):
        conds = new_for_alert(session, a)
        n = _count(session, conds)
        alerts.append(schemas.InboxAlert(alert=_out(session, a, new=n), new=n,
                                         items=_newest(session, conds, PREVIEW) if n else []))
    companies = []
    for w, c in session.execute(
        select(WatchedCompany, CanonicalCompany).join(CanonicalCompany, CanonicalCompany.id == WatchedCompany.company_id)
        .where(WatchedCompany.user_id == user.id).order_by(CanonicalCompany.canonical_name)
    ):
        conds = _watched_new(user.id, w)
        n = _count(session, conds)
        if n:
            companies.append(schemas.InboxCompany(
                company=schemas.JobCompany(id=c.id, name=c.canonical_name, is_tech=c.is_tech, segment=c.tech_segment),
                seen_at=w.seen_at or w.created_at, new=n, items=_newest(session, conds, PREVIEW)))
    total = sum(g.new for g in alerts) + sum(g.new for g in companies)
    return schemas.InboxOut(new=total, alerts=alerts, companies=companies)


@router.get("/me/inbox/count")
def inbox_count(user: UserDep, session: SessionDep, response: Response) -> dict[str, int]:
    """Just the number, for the badge in the header."""
    _private(response)
    n = sum(_count(session, new_for_alert(session, a)) for a in _alerts(session, user.id))
    n += sum(_count(session, _watched_new(user.id, w))
             for w in session.scalars(select(WatchedCompany).where(WatchedCompany.user_id == user.id)))
    return {"new": n}


@router.post("/me/inbox/seen", status_code=204)
def mark_seen(body: schemas.InboxSeen, user: UserDep, session: SessionDep):
    """The user has looked: one alert, one watched company, or (neither given) everything."""
    now = utcnow()
    everything = body.alert_id is None and body.company_id is None
    for a in _alerts(session, user.id):
        if everything or a.id == body.alert_id:
            a.seen_at = now
    for w in session.scalars(select(WatchedCompany).where(WatchedCompany.user_id == user.id)):
        if everything or w.company_id == body.company_id:
            w.seen_at = now
    session.commit()
    return Response(status_code=204)


# -- private feed and unsubscribe (by token, no session) -----------------------------------------


def _by_token(session: Session, token: str) -> JobAlert:
    a = session.scalar(select(JobAlert).where(JobAlert.token == token)) if 16 <= len(token) <= 64 else None
    if a is None:
        raise HTTPException(404, "no such alert")
    return a


@router.get("/feeds/alerts/{token}", response_model=schemas.AlertFeed)
def alert_feed(token: str, session: SessionDep, response: Response):
    """The alert's newest matching roles, for its RSS feed. Doesn't change what's "new" in the app."""
    response.headers["Cache-Control"] = "private, max-age=900"
    a = _by_token(session, token)
    return schemas.AlertFeed(label=alert_label(a),
                             items=_newest(session, [*alert_conditions(a), _not_hidden(a.user_id)], FEED_SIZE))


@router.post("/alerts/{token}/unsubscribe", status_code=204)
def unsubscribe(token: str, session: SessionDep):
    """Stop this alert's emails (the link in each email)."""
    _by_token(session, token).email = "off"
    session.commit()
    return Response(status_code=204)


