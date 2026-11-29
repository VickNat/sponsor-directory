"""Deployment behaviour: Postgres URL handling, serverless defaults, CDN cache headers."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import Settings
from app.entities.seeds import load_seeds
from app.main import create_app
from app.models import CanonicalCompany


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgres://u:p@ep-x-pooler.eu-west-2.aws.neon.tech/neondb?sslmode=require",
         "postgresql+psycopg://u:p@ep-x-pooler.eu-west-2.aws.neon.tech/neondb?sslmode=require"),
        ("postgresql://u:p@h/db?sslmode=require&channel_binding=require",
         "postgresql+psycopg://u:p@h/db?sslmode=require&channel_binding=require"),
        ("postgresql+psycopg://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
        ("sqlite:///x.db", "sqlite:///x.db"),
    ],
)
def test_database_url_uses_psycopg3(given, expected):
    assert Settings(database_url=given).database_url == expected


def test_serverless_defaults(monkeypatch):
    monkeypatch.delenv("SCHEDULER_ENABLED", raising=False)
    monkeypatch.setenv("VERCEL", "1")
    s = Settings()
    assert (s.scheduler_enabled, s.manual_refresh_enabled) == (False, False)

    monkeypatch.delenv("VERCEL")
    s = Settings()
    assert (s.scheduler_enabled, s.manual_refresh_enabled) == (True, True)


def test_explicit_env_beats_serverless_default(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("MANUAL_REFRESH_ENABLED", "true")
    assert Settings().manual_refresh_enabled is True


def _client(session_factory, **kw):
    settings = Settings(**({"scheduler_enabled": False} | kw))
    return TestClient(create_app(settings, session_factory))


def test_refresh_disabled_on_serverless(session_factory):
    with _client(session_factory, manual_refresh_enabled=False) as c:
        resp = c.post("/refresh")
    assert resp.status_code == 501 and "scheduled job" in resp.json()["detail"]


def test_read_endpoints_are_cdn_cacheable(session_factory):
    with session_factory() as s:
        load_seeds(s)
        s.commit()
        cid = s.scalar(select(func.min(CanonicalCompany.id)))
    with _client(session_factory) as c:
        for path in ("/companies", "/stats", "/changes", "/sources", f"/companies/{cid}",
                     f"/companies/{cid}/trend"):
            assert "s-maxage=300" in c.get(path).headers["cache-control"], path
        assert "cache-control" not in c.get("/companies/999999").headers  # 404
        assert c.get("/health").headers["cache-control"] == "no-store"
        assert c.get("/health/ingestion").headers["cache-control"] == "no-store"
        assert "cache-control" not in c.get("/companies", params={"page_size": 999}).headers  # 422


def test_cdn_caching_can_be_turned_off(session_factory):
    with _client(session_factory, cache_max_age_seconds=0) as c:
        assert "cache-control" not in c.get("/companies").headers
