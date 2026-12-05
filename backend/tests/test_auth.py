"""The API knows who is calling from the Better Auth session table (GET /me)."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.auth import _as_utc
from app.config import Settings
from app.main import create_app
from app.models import utcnow

NOW = utcnow()


@pytest.fixture
def client(session_factory):
    with session_factory() as s:
        s.execute(text("INSERT INTO auth_user (id, name, email, email_verified, image, created_at, updated_at) "
                       "VALUES ('u1', 'Ada', 'ada@example.com', 1, NULL, :t, :t)"), {"t": NOW.isoformat()})
        sessions = [
            ("s-iso", "tok-iso", (NOW + timedelta(days=1)).isoformat().replace("+00:00", "Z")),  # ISO text
            ("s-ms", "tok-ms", int((NOW + timedelta(days=1)).timestamp() * 1000)),  # epoch ms
            ("s-old", "tok-expired", (NOW - timedelta(minutes=1)).isoformat()),
        ]
        for sid, token, expires in sessions:
            s.execute(text("INSERT INTO auth_session (id, user_id, token, expires_at, created_at, updated_at) "
                           "VALUES (:id, 'u1', :token, :exp, :t, :t)"),
                      {"id": sid, "token": token, "exp": expires, "t": NOW.isoformat()})
        s.commit()
    with TestClient(create_app(Settings(scheduler_enabled=False), session_factory)) as c:
        yield c


def me(client, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.get("/me", headers=headers)


def test_valid_sessions_identify_the_user(client):
    for token in ("tok-iso", "tok-ms"):
        r = me(client, token)
        assert r.status_code == 200, r.text
        assert r.json() == {"id": "u1", "name": "Ada", "email": "ada@example.com", "image": None}
        assert r.headers["cache-control"] == "private, no-store"


def test_missing_wrong_or_expired_tokens_are_refused(client):
    assert me(client).status_code == 401
    assert me(client, "nope").status_code == 401
    assert me(client, "tok-expired").status_code == 401
    assert client.get("/me", headers={"Authorization": "Basic tok-iso"}).status_code == 401


def test_signing_out_ends_access(client, session_factory):
    with session_factory() as s:
        s.execute(text("DELETE FROM auth_session WHERE token = 'tok-iso'"))
        s.commit()
    assert me(client, "tok-iso").status_code == 401


def test_date_formats():
    assert _as_utc("2026-12-05T10:00:00.000Z").isoformat() == "2026-12-05T10:00:00+00:00"
    assert _as_utc(1796479200000) == _as_utc("1796479200000")
    assert _as_utc("garbage") is None and _as_utc(None) is None
