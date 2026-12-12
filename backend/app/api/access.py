"""Who may call the API, and how often.

With FRONTEND_API_KEY set (production), every endpoint except /health* and the docs needs one of:

- the website's key, sent by its server as the `_k` query parameter. In the URL rather than a
  header so Vercel's CDN keeps cached responses per key: a request without it is a cache miss and
  reaches this check. Not rate-limited.
- a personal API key (`X-API-Key`), made on the account page: GET on the public directory and
  jobs endpoints only, never cached by the CDN, and limited per minute and per day with counters
  in the database (shared by every serverless instance).

Without FRONTEND_API_KEY the API is open, as in local development.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.auth import UserDep
from app.api.deps import SessionDep
from app.config import Settings
from app.models import ApiKey, RateCounter, utcnow
from app.plans import plan_for

# The public data API: what the CDN may cache, and all a personal key can read.
PUBLIC_PATHS = frozenset({
    "/companies", "/companies.csv", "/stats", "/changes", "/sources", "/sectors", "/new-sponsors",
    "/sitemap/companies", "/sitemap/jobs", "/jobs", "/jobs/elsewhere",
})
PUBLIC_PREFIXES = ("/companies/", "/jobs/")  # /companies/{id}, /companies/{id}/trend, /jobs/{id}
# Open to anyone: the docs, and Dodo's webhook (it proves itself with a signature instead).
OPEN_PATHS = frozenset({"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json", "/billing/dodo"})

KEY_PREFIX = "lf_"
MAX_KEYS = 3


def is_public(path: str) -> bool:
    return path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


# -- rate limiting -------------------------------------------------------------------------------


def hit(session: Session, bucket: str, window_start: datetime) -> int:
    """Count one request in (bucket, window) and return the window's total so far."""
    if session.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    t = RateCounter.__table__
    stmt = (insert(t).values(bucket=bucket, window_start=window_start, count=1)
            .on_conflict_do_update(index_elements=["bucket", "window_start"], set_={"count": t.c.count + 1})
            .returning(t.c.count))
    return session.execute(stmt).scalar_one()


@dataclass
class Verdict:
    ok: bool
    status: int = 200
    detail: str = ""
    limit: int = 0  # per day
    remaining: int = 0
    retry_after: int = 0
    user_id: str = ""


def check_key(session: Session, settings: Settings, key: str, now: datetime | None = None) -> Verdict:
    """Is this personal key valid and under its limits? Counts the request if so."""
    now = now or utcnow()
    k = session.scalar(select(ApiKey).where(ApiKey.key_hash == hash_key(key), ApiKey.revoked_at.is_(None)))
    if k is None:
        return Verdict(False, 401, "Unknown or revoked API key.")
    minute = now.replace(second=0, microsecond=0)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    per_min = hit(session, f"key:{k.id}:min", minute)
    per_day = hit(session, f"key:{k.id}:day", day)
    if per_day == 1:  # first request today: forget this key's old windows
        session.execute(delete(RateCounter).where(RateCounter.bucket.like(f"key:{k.id}:%"),
                                                  RateCounter.window_start < day))
    if k.last_used_at is None or now - k.last_used_at > timedelta(hours=1):
        session.execute(update(ApiKey).where(ApiKey.id == k.id).values(last_used_at=now))
    session.commit()
    per_day_limit = plan_for(session, k.user_id, settings, now).limits.api_per_day  # Free 1,000; Pro 10,000
    v = Verdict(True, limit=per_day_limit, remaining=max(0, per_day_limit - per_day), user_id=k.user_id)
    if per_day > per_day_limit:
        return Verdict(False, 429, f"Daily limit of {per_day_limit} requests reached.",
                       v.limit, 0, int((day + timedelta(days=1) - now).total_seconds()) + 1)
    if per_min > settings.api_key_per_minute:
        return Verdict(False, 429, f"More than {settings.api_key_per_minute} requests in a minute.",
                       v.limit, v.remaining, 60 - now.second)
    return v


async def gate(request: Request, call_next):
    """The access middleware. Sets request.state.caller: open | frontend | key."""
    settings: Settings = request.app.state.settings
    path = request.url.path
    request.state.caller = "open"
    if not settings.frontend_api_key or path in OPEN_PATHS or path.startswith("/health") or request.method == "OPTIONS":
        return await call_next(request)
    site_key = request.query_params.get("_k") or request.headers.get("x-landfall-key")
    if site_key and hmac.compare_digest(site_key.encode(), settings.frontend_api_key.encode()):
        request.state.caller = "frontend"
        return await call_next(request)
    key = request.headers.get("x-api-key")
    if not key:
        return JSONResponse({"detail": "An API key is required (X-API-Key header). Create one on your Landfall account page."},
                            status_code=401)
    if request.method != "GET" or not is_public(path):
        return JSONResponse({"detail": "API keys can read the directory and jobs endpoints only."}, status_code=403)

    def check() -> Verdict:
        with request.app.state.session_factory() as session:
            return check_key(session, settings, key)

    v = await run_in_threadpool(check)
    if not v.ok:
        headers = {"Retry-After": str(v.retry_after)} if v.status == 429 else {}
        if v.limit:
            headers |= {"X-RateLimit-Limit": str(v.limit), "X-RateLimit-Remaining": str(v.remaining)}
        return JSONResponse({"detail": v.detail}, status_code=v.status, headers=headers)
    request.state.caller = "key"
    request.state.key_user_id = v.user_id
    response = await call_next(request)
    response.headers["X-RateLimit-Limit"] = str(v.limit)
    response.headers["X-RateLimit-Remaining"] = str(v.remaining)
    return response


# -- managing keys (signed in) -------------------------------------------------------------------

router = APIRouter(prefix="/me/api-keys", tags=["account"])


class KeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)


class KeyOut(BaseModel):
    id: int
    name: str
    prefix: str  # "lf_AbC1…": enough to tell keys apart
    created_at: datetime
    last_used_at: datetime | None


class NewKeyOut(KeyOut):
    key: str  # shown once


def _out(k: ApiKey) -> KeyOut:
    return KeyOut(id=k.id, name=k.name, prefix=k.prefix, created_at=k.created_at, last_used_at=k.last_used_at)


def _active(session: Session, user_id: str) -> list[ApiKey]:
    return list(session.scalars(select(ApiKey).where(ApiKey.user_id == user_id, ApiKey.revoked_at.is_(None))
                                .order_by(ApiKey.created_at.desc())))


@router.get("", response_model=list[KeyOut])
def list_keys(user: UserDep, session: SessionDep, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return [_out(k) for k in _active(session, user.id)]


@router.post("", response_model=NewKeyOut)
def create_key(body: KeyIn, user: UserDep, session: SessionDep, response: Response):
    """A new key. The full key is in this response only; we keep its hash."""
    response.headers["Cache-Control"] = "private, no-store"
    if len(_active(session, user.id)) >= MAX_KEYS:
        raise HTTPException(409, f"You can have up to {MAX_KEYS} keys. Revoke one first.")
    key = KEY_PREFIX + secrets.token_urlsafe(30)
    k = ApiKey(user_id=user.id, name=body.name.strip(), prefix=key[:8], key_hash=hash_key(key))
    session.add(k)
    session.commit()
    return NewKeyOut(**_out(k).model_dump(), key=key)


@router.delete("/{key_id}", status_code=204)
def revoke_key(key_id: int, user: UserDep, session: SessionDep):
    k = session.get(ApiKey, key_id)
    if k is None or k.user_id != user.id or k.revoked_at is not None:
        raise HTTPException(404, "not one of your keys")
    k.revoked_at = utcnow()
    session.commit()
    return Response(status_code=204)
