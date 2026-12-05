"""The signed-in user's plan (Free or Pro) and its limits, and the Pro waitlist."""

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete

from app.api.auth import UserDep
from app.api.deps import SessionDep
from app.models import ProWaitlist
from app.plans import plan_for

router = APIRouter(prefix="/me/plan", tags=["account"])


@router.get("")
def my_plan(request: Request, user: UserDep, session: SessionDep, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    p = plan_for(session, user.id, request.app.state.settings)
    return {**p.as_dict(), "on_waitlist": session.get(ProWaitlist, user.id) is not None}


class WaitlistIn(BaseModel):
    country: str = Field(default="", max_length=2)  # where they are (for regional prices)


@router.post("/waitlist", status_code=204)
def join_waitlist(body: WaitlistIn, user: UserDep, session: SessionDep):
    """Tell me when Pro can be bought."""
    country = body.country.upper() if body.country.isalpha() else ""
    row = session.get(ProWaitlist, user.id) or ProWaitlist(user_id=user.id)
    row.country = country
    session.add(row)
    session.commit()
    return Response(status_code=204)


@router.delete("/waitlist", status_code=204)
def leave_waitlist(user: UserDep, session: SessionDep):
    session.execute(delete(ProWaitlist).where(ProWaitlist.user_id == user.id))
    session.commit()
    return Response(status_code=204)
