"""Who is calling: the signed-in user behind a request, from the Better Auth session table.

The frontend's server forwards the session token it got from Better Auth as
`Authorization: Bearer <token>`; the browser never talks to the API with it. A token is valid
while its auth_session row exists and hasn't expired. Signing out or deleting the account removes
the row, so access ends at once.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import SessionDep
from app.models import utcnow

router = APIRouter(tags=["account"])


@dataclass
class CurrentUser:
    id: str
    name: str
    email: str
    image: str | None


def _as_utc(value) -> datetime | None:
    """Better Auth's dates as stored: a datetime (Postgres), or text / epoch ms (SQLite)."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000 if value > 1e11 else value, timezone.utc)
    s = str(value).strip()
    if s.isdigit():
        return _as_utc(int(s))
    try:
        parsed = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def user_for_token(session: Session, token: str) -> CurrentUser | None:
    row = session.execute(
        text("SELECT u.id, u.name, u.email, u.image, s.expires_at FROM auth_session s "
             "JOIN auth_user u ON u.id = s.user_id WHERE s.token = :token"),
        {"token": token},
    ).first()
    if row is None:
        return None
    expires = _as_utc(row.expires_at)
    if expires is None or expires <= utcnow():
        return None
    return CurrentUser(id=row.id, name=row.name, email=row.email, image=row.image)


def _bearer(authorization: str | None) -> str | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization[7:].strip()
    return token or None


def optional_user(session: SessionDep, authorization: Annotated[str | None, Header()] = None) -> CurrentUser | None:
    token = _bearer(authorization)
    return user_for_token(session, token) if token else None


def current_user(user: Annotated[CurrentUser | None, Depends(optional_user)]) -> CurrentUser:
    if user is None:
        raise HTTPException(401, "sign in required", headers={"WWW-Authenticate": "Bearer"})
    return user


UserDep = Annotated[CurrentUser, Depends(current_user)]
OptionalUserDep = Annotated[CurrentUser | None, Depends(optional_user)]


@router.get("/me")
def me(user: UserDep, response: Response) -> dict:
    """The signed-in user (needs the session token as a Bearer token)."""
    response.headers["Cache-Control"] = "private, no-store"
    return {"id": user.id, "name": user.name, "email": user.email, "image": user.image}
