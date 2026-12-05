"""What a signed-in user keeps: saved roles with application status and notes, hidden roles, and
watched companies. Every route needs a session (app.api.auth) and answers `private, no-store`.
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.auth import UserDep
from app.api.deps import SessionDep
from app.models import (
    SAVED_STATUSES,
    CanonicalCompany,
    HiddenJob,
    Job,
    SavedJob,
    WatchedCompany,
    utcnow,
)
from app.plans import plan_for

router = APIRouter(prefix="/me", tags=["account"])
MAX_IDS = 200
NOTES_MAX = 4000


def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


def _out(s: SavedJob) -> schemas.SavedJobOut:
    return schemas.SavedJobOut(
        id=s.id, job_id=s.job_id, open=s.job_id is not None, company_id=s.company_id, title=s.title,
        company_name=s.company_name, location=s.location, countries=[c for c in s.countries.split(",") if c],
        url=s.url, sponsorship=s.sponsorship, status=s.status, notes=s.notes, applied_at=s.applied_at,
        created_at=s.created_at, updated_at=s.updated_at,
    )


def _ids(raw: str | None) -> list[int]:
    out = []
    for part in (raw or "").split(",")[:MAX_IDS]:
        part = part.strip()
        if part.isdigit():
            out.append(int(part))
    return out


def _owned(session: Session, user_id: str, saved_id: int) -> SavedJob:
    s = session.get(SavedJob, saved_id)
    if s is None or s.user_id != user_id:
        raise HTTPException(404, "not in your saved roles")
    return s


# -- marks for a page ----------------------------------------------------------------------------


@router.get("/marks", response_model=schemas.MarksOut)
def marks(
    user: UserDep, session: SessionDep, response: Response,
    jobs: Annotated[str | None, Query(description="Comma-separated job ids")] = None,
    companies: Annotated[str | None, Query(description="Comma-separated company ids")] = None,
):
    """Which of these roles the user saved or hid, and which of these companies they watch."""
    _private(response)
    job_ids, company_ids = _ids(jobs), _ids(companies)
    saved = session.scalars(select(SavedJob).where(SavedJob.user_id == user.id, SavedJob.job_id.in_(job_ids))).all() if job_ids else []
    hidden = session.scalars(select(HiddenJob.job_id).where(HiddenJob.user_id == user.id, HiddenJob.job_id.in_(job_ids))).all() if job_ids else []
    watched = session.scalars(
        select(WatchedCompany.company_id).where(WatchedCompany.user_id == user.id, WatchedCompany.company_id.in_(company_ids))
    ).all() if company_ids else []
    return schemas.MarksOut(saved={s.job_id: _out(s) for s in saved if s.job_id}, hidden=list(hidden), watched=list(watched))


# -- saved roles and the application tracker -----------------------------------------------------


@router.get("/saved", response_model=list[schemas.SavedJobOut])
def list_saved(user: UserDep, session: SessionDep, response: Response):
    """Everything the user saved, most recently changed first."""
    _private(response)
    rows = session.scalars(select(SavedJob).where(SavedJob.user_id == user.id).order_by(SavedJob.updated_at.desc(), SavedJob.id.desc()))
    return [_out(s) for s in rows]


@router.post("/saved/{job_id}", response_model=schemas.SavedJobOut)
def save_job(job_id: int, user: UserDep, session: SessionDep, response: Response):
    """Save an open role (idempotent: saving it again returns the existing entry)."""
    _private(response)
    existing = session.scalar(select(SavedJob).where(SavedJob.user_id == user.id, SavedJob.job_id == job_id))
    if existing:
        return _out(existing)
    row = session.execute(
        select(Job, CanonicalCompany.canonical_name).join(CanonicalCompany, CanonicalCompany.id == Job.company_id)
        .where(Job.id == job_id)
    ).first()
    if row is None:
        raise HTTPException(404, "that role is no longer open")
    job, company_name = row
    now = utcnow()
    s = SavedJob(user_id=user.id, job_id=job.id, company_id=job.company_id, title=job.title, company_name=company_name,
                 location=job.location, countries=job.countries, url=job.url, sponsorship=job.sponsorship,
                 status="saved", created_at=now, updated_at=now)
    session.add(s)
    session.execute(delete(HiddenJob).where(HiddenJob.user_id == user.id, HiddenJob.job_id == job_id))  # saving unhides
    session.commit()
    return _out(s)


@router.patch("/saved/{saved_id}", response_model=schemas.SavedJobOut)
def update_saved(saved_id: int, body: schemas.SavedJobUpdate, user: UserDep, session: SessionDep, response: Response):
    """Move a saved role along (saved -> applied -> interviewing -> offer / rejected) or edit notes."""
    _private(response)
    s = _owned(session, user.id, saved_id)
    if body.status is not None:
        if body.status not in SAVED_STATUSES:
            raise HTTPException(422, f"status must be one of {', '.join(SAVED_STATUSES)}")
        if body.status != "saved" and s.applied_at is None:
            s.applied_at = utcnow()
        s.status = body.status
    if body.notes is not None:
        s.notes = body.notes.strip()[:NOTES_MAX] or None
    s.updated_at = utcnow()
    session.commit()
    return _out(s)


@router.delete("/saved/{saved_id}", status_code=204)
def remove_saved(saved_id: int, user: UserDep, session: SessionDep):
    session.delete(_owned(session, user.id, saved_id))
    session.commit()
    return Response(status_code=204, headers={"Cache-Control": "private, no-store"})


# -- hidden roles --------------------------------------------------------------------------------


@router.post("/hidden/{job_id}", status_code=204)
def hide_job(job_id: int, user: UserDep, session: SessionDep):
    """Hide a role from the user's lists (idempotent)."""
    if session.get(Job, job_id) is None:
        raise HTTPException(404, "that role is no longer open")
    if session.get(HiddenJob, (user.id, job_id)) is None:
        session.add(HiddenJob(user_id=user.id, job_id=job_id, created_at=utcnow()))
        session.commit()
    return Response(status_code=204, headers={"Cache-Control": "private, no-store"})


@router.delete("/hidden/{job_id}", status_code=204)
def unhide_job(job_id: int, user: UserDep, session: SessionDep):
    session.execute(delete(HiddenJob).where(HiddenJob.user_id == user.id, HiddenJob.job_id == job_id))
    session.commit()
    return Response(status_code=204, headers={"Cache-Control": "private, no-store"})


@router.get("/hidden", response_model=list[schemas.HiddenJobOut])
def list_hidden(user: UserDep, session: SessionDep, response: Response):
    """Roles the user marked "Not interested", newest first (to undo from My jobs)."""
    _private(response)
    rows = session.execute(
        select(Job, CanonicalCompany.canonical_name)
        .join(HiddenJob, HiddenJob.job_id == Job.id)
        .join(CanonicalCompany, CanonicalCompany.id == Job.company_id)
        .where(HiddenJob.user_id == user.id)
        .order_by(HiddenJob.created_at.desc())
    ).all()
    return [schemas.HiddenJobOut(job_id=j.id, title=j.title, company_id=j.company_id, company_name=name)
            for j, name in rows]


# -- watched companies ---------------------------------------------------------------------------


@router.get("/watching", response_model=list[schemas.WatchedCompanyOut])
def list_watching(user: UserDep, session: SessionDep, response: Response):
    _private(response)
    roles = select(Job.company_id, func.count().label("n")).group_by(Job.company_id).subquery()
    rows = session.execute(
        select(CanonicalCompany, WatchedCompany.created_at, func.coalesce(roles.c.n, 0))
        .join(WatchedCompany, WatchedCompany.company_id == CanonicalCompany.id)
        .outerjoin(roles, roles.c.company_id == CanonicalCompany.id)
        .where(WatchedCompany.user_id == user.id)
        .order_by(WatchedCompany.created_at.desc())
    ).all()
    return [schemas.WatchedCompanyOut(id=c.id, name=c.canonical_name, segment=c.tech_segment,
                                      countries=[x for x in c.sponsor_countries.split(",") if x],
                                      open_roles=n, watched_at=at) for c, at, n in rows]


@router.put("/watching/{company_id}", status_code=204)
def watch_company(company_id: int, request: Request, user: UserDep, session: SessionDep):
    """Follow a company (Free: 10, Pro: 100)."""
    if session.get(CanonicalCompany, company_id) is None:
        raise HTTPException(404, f"no company with id {company_id}")
    if session.get(WatchedCompany, (user.id, company_id)) is None:
        plan = plan_for(session, user.id, request.app.state.settings)
        n = session.scalar(select(func.count()).select_from(WatchedCompany).where(WatchedCompany.user_id == user.id))
        if (n or 0) >= plan.limits.watched:
            more = "" if plan.plan == "pro" else " Pro can watch 100."
            raise HTTPException(409, f"Your plan can watch {plan.limits.watched} companies.{more}")
        session.add(WatchedCompany(user_id=user.id, company_id=company_id, created_at=utcnow()))
        session.commit()
    return Response(status_code=204, headers={"Cache-Control": "private, no-store"})


@router.delete("/watching/{company_id}", status_code=204)
def unwatch_company(company_id: int, user: UserDep, session: SessionDep):
    session.execute(delete(WatchedCompany).where(WatchedCompany.user_id == user.id, WatchedCompany.company_id == company_id))
    session.commit()
    return Response(status_code=204, headers={"Cache-Control": "private, no-store"})
