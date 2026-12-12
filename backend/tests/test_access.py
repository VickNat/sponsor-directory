"""API access: the website's key, personal API keys with rate limits, and CSV caps."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.api.access import check_key
from app.config import Settings
from app.main import create_app
from app.models import CanonicalCompany
from tests import test_me
from tests.test_me import as_user

client = test_me.client  # signed-in users u1/u2 (tok-1/tok-2), Stripe and two roles
SITE = "site-secret"


@pytest.fixture
def gated(client, session_factory):
    """The same database, behind the access gate (FRONTEND_API_KEY set), tight limits."""
    with session_factory() as s:
        for i in range(3):
            s.add(CanonicalCompany(canonical_name=f"Acme {i}", name_key=f"acme {i}", sponsor_countries="GB"))
        s.commit()
    settings = Settings(scheduler_enabled=False, frontend_api_key=SITE, api_key_per_minute=3, api_key_per_day=5,
                        csv_free_rows=2)
    with TestClient(create_app(settings, session_factory)) as c:
        yield c


def _new_key(gated) -> str:
    r = gated.post("/me/api-keys", params={"_k": SITE}, json={"name": "laptop"}, headers=as_user())
    assert r.status_code == 200
    return r.json()["key"]


def test_open_without_a_site_key(client):
    assert client.get("/stats").status_code == 200  # FRONTEND_API_KEY unset: local development


def test_site_key_and_open_paths(gated):
    assert gated.get("/stats").status_code == 401
    assert gated.get("/stats", params={"_k": "wrong"}).status_code == 401
    r = gated.get("/stats", params={"_k": SITE})
    assert r.status_code == 200 and "s-maxage" in r.headers["cache-control"]
    assert gated.get("/stats", headers={"X-Landfall-Key": SITE}).status_code == 200
    assert gated.get("/health").status_code == 200 and gated.get("/openapi.json").status_code == 200
    assert gated.get("/me", headers=as_user()).status_code == 401  # a session alone isn't enough
    assert gated.get("/me", params={"_k": SITE}, headers=as_user()).status_code == 200


def test_personal_keys(gated):
    key = _new_key(gated)
    assert key.startswith("lf_")
    listed = gated.get("/me/api-keys", params={"_k": SITE}, headers=as_user()).json()
    assert [(k["name"], k["prefix"]) for k in listed] == [("laptop", key[:8])] and "key" not in listed[0]
    assert gated.get("/me/api-keys", params={"_k": SITE}, headers=as_user("tok-2")).json() == []

    r = gated.get("/stats", headers={"X-API-Key": key})
    assert r.status_code == 200 and r.headers["x-ratelimit-remaining"] == "4"
    assert r.headers["cache-control"] == "private, max-age=60"  # never in the CDN for keyless requests
    assert gated.get("/stats", headers={"X-API-Key": key + "x"}).status_code == 401
    assert gated.get("/me", headers={"X-API-Key": key, **as_user()}).status_code == 403  # public data only
    assert gated.post("/partners/click", headers={"X-API-Key": key}, json={}).status_code == 403

    # 3 a minute: the fourth is refused with Retry-After.
    gated.get("/stats", headers={"X-API-Key": key})
    gated.get("/stats", headers={"X-API-Key": key})
    r = gated.get("/stats", headers={"X-API-Key": key})
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0

    # Revoked keys stop working; three active keys at most.
    kid = listed[0]["id"]
    assert gated.delete(f"/me/api-keys/{kid}", params={"_k": SITE}, headers=as_user("tok-2")).status_code == 404
    assert gated.delete(f"/me/api-keys/{kid}", params={"_k": SITE}, headers=as_user()).status_code == 204
    assert gated.get("/stats", headers={"X-API-Key": key}).status_code == 401
    for _ in range(3):
        _new_key(gated)
    r = gated.post("/me/api-keys", params={"_k": SITE}, json={"name": "one more"}, headers=as_user())
    assert r.status_code == 409


def test_daily_limit_resets_next_day(gated, session_factory):
    key = _new_key(gated)
    settings = Settings(api_key_per_minute=100, api_key_per_day=2)
    day1 = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
    with session_factory() as s:
        assert [check_key(s, settings, key, day1 + timedelta(minutes=i)).status for i in range(3)] == [200, 200, 429]
        assert check_key(s, settings, key, day1 + timedelta(days=1)).status == 200


def test_csv_cap(gated):
    site = gated.get("/companies.csv", params={"_k": SITE, "scope": "all"})
    assert site.status_code == 200 and site.headers["x-truncated"] == "false"
    small = gated.get("/companies.csv", params={"_k": SITE, "scope": "all", "limit": 1})
    assert small.text.count("\r\n") == 2 and small.headers["x-truncated"] == "true"
    key = _new_key(gated)
    r = gated.get("/companies.csv", params={"scope": "all", "limit": 100}, headers={"X-API-Key": key})
    assert r.text.count("\r\n") == 3 and r.headers["x-truncated"] == "true"  # header + csv_free_rows (2)


def test_pro_keys_get_more(gated, session_factory):
    from app.models import UserPlan, utcnow

    key = _new_key(gated)
    with session_factory() as s:
        assert check_key(s, Settings(api_key_per_minute=100), key).limit == 1000
        s.add(UserPlan(user_id="u1", plan="pro", period_end=utcnow() + timedelta(days=30)))
        s.commit()
        assert check_key(s, Settings(api_key_per_minute=100), key).limit == 10_000
    r = gated.get("/companies.csv", params={"scope": "all", "limit": 100}, headers={"X-API-Key": key})
    assert r.headers["x-truncated"] == "false"  # Pro: past the free 2-row cap


def test_api_keys_get_no_job_text(gated, session_factory):
    from app.models import Job, JobBoard

    with session_factory() as s:
        c = s.query(CanonicalCompany).first()
        b = JobBoard(company_id=c.id, ats="greenhouse", board="acme")
        s.add(b)
        s.flush()
        j = Job(board_id=b.id, company_id=c.id, external_id="x", title="Engineer", url="https://x", countries="GB",
                description="The full role text.")
        s.add(j)
        s.commit()
        jid = j.id
    key = _new_key(gated)
    assert gated.get(f"/jobs/{jid}", params={"_k": SITE}).json()["description"] == "The full role text."
    assert gated.get(f"/jobs/{jid}", headers={"X-API-Key": key}).json()["description"] is None
