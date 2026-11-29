"""Scheduler wiring, refresh guard and POST /refresh. Ingestion itself is faked (no network)."""

import threading
import time
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import scheduler as sched
from app.config import Settings
from app.main import create_app
from app.models import IngestionRun, RunStatus, utcnow
from app.sources import available_sources

ALL = sorted(available_sources())


def wait_until(predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def fake_ingest(monkeypatch):
    """Replace real ingestion inside the scheduler with a recorder."""
    calls: list[str] = []
    done = threading.Event()
    behaviour: dict[str, Exception] = {}

    def _fake(key):
        calls.append(key)
        if key in behaviour:
            raise behaviour[key]
        done.set()
        return SimpleNamespace(id=len(calls), status=RunStatus.success)

    monkeypatch.setattr(sched, "ingest", _fake)
    monkeypatch.setattr(sched, "seed_and_map", lambda: None)  # mapping is tested separately
    return SimpleNamespace(calls=calls, done=done, fail=behaviour)


@pytest.fixture(autouse=True)
def guard_released():
    yield
    assert wait_until(lambda: not sched._refresh_guard.locked()), "refresh guard leaked"


def add_run(factory, *, status, started_ago: timedelta, finished: bool = True, source: str = "uk"):
    with factory() as s:
        started = utcnow() - started_ago
        s.add(IngestionRun(source=source, started_at=started, finished_at=started if finished else None,
                           status=status, rows_fetched=1, added=0, removed=0))
        s.commit()


def settings(**kw) -> Settings:
    return Settings(**({"scheduler_enabled": False, "refresh_on_startup": False} | kw))


# -- scheduler construction ----------------------------------------------------------------------


def test_daily_job_at_configured_utc_time(session_factory):
    s = sched.build_scheduler(settings(refresh_hour_utc=5, refresh_minute_utc=30), session_factory)
    assert [j.id for j in s.get_jobs()] == ["daily-refresh"]
    trigger = s.get_job("daily-refresh").trigger
    fields = {f.name: str(f) for f in trigger.fields}
    assert (fields["hour"], fields["minute"], str(trigger.timezone)) == ("5", "30", "UTC")
    assert s.get_job("daily-refresh").args == (ALL,)


def test_startup_refresh_when_never_ingested(session_factory):
    s = sched.build_scheduler(settings(refresh_on_startup=True), session_factory)
    assert s.get_job("startup-refresh").args == (ALL,)


def test_startup_refresh_skipped_when_data_is_fresh(session_factory):
    for source in ALL:
        add_run(session_factory, status=RunStatus.success, started_ago=timedelta(hours=2), source=source)
    s = sched.build_scheduler(settings(refresh_on_startup=True), session_factory)
    assert s.get_job("startup-refresh") is None


def test_startup_refresh_runs_when_last_success_is_old(session_factory):
    add_run(session_factory, status=RunStatus.success, started_ago=timedelta(hours=13))
    add_run(session_factory, status=RunStatus.failed, started_ago=timedelta(hours=1))  # failures don't count
    s = sched.build_scheduler(settings(refresh_on_startup=True), session_factory)
    assert s.get_job("startup-refresh") is not None


# -- refresh_sources -----------------------------------------------------------------------------


def test_refresh_continues_past_a_failing_source(fake_ingest):
    fake_ingest.fail["a"] = RuntimeError("boom")
    sched.refresh_sources(["a", "b"])
    assert fake_ingest.calls == ["a", "b"]


def test_refresh_skipped_while_another_holds_the_guard(fake_ingest):
    assert sched._refresh_guard.acquire(blocking=False)
    try:
        sched.refresh_sources(["uk"])
    finally:
        sched._refresh_guard.release()
    assert fake_ingest.calls == []


# -- lifespan ------------------------------------------------------------------------------------


def test_app_starts_and_stops_the_scheduler(session_factory, fake_ingest):
    app = create_app(settings(scheduler_enabled=True), session_factory)
    with TestClient(app) as c:
        scheduler = app.state.scheduler
        assert scheduler.running
        info = c.get("/health/ingestion").json()["scheduler"]
        assert info["enabled"] is True and info["next_refresh_at"].endswith("06:00:00Z")
    assert not scheduler.running
    assert fake_ingest.calls == []  # startup refresh disabled in these settings


def test_startup_refresh_runs_in_background(session_factory, fake_ingest):
    app = create_app(settings(scheduler_enabled=True, refresh_on_startup=True), session_factory)
    with TestClient(app):
        assert wait_until(lambda: fake_ingest.calls == ALL)


def test_scheduler_disabled(session_factory):
    with TestClient(create_app(settings(), session_factory)) as c:
        assert c.get("/health/ingestion").json()["scheduler"] == {"enabled": False, "next_refresh_at": None}


# -- POST /refresh -------------------------------------------------------------------------------


@pytest.fixture
def client(session_factory):
    with TestClient(create_app(settings(), session_factory)) as c:
        c.session_factory = session_factory
        yield c


def test_refresh_starts_in_background(client, fake_ingest):
    resp = client.post("/refresh")
    assert resp.status_code == 202
    assert resp.json() == {"status": "started", "sources": ALL, "poll": "/health/ingestion"}
    assert wait_until(lambda: fake_ingest.calls == ALL)


def test_refresh_single_source_and_unknown_source(client, fake_ingest):
    assert client.post("/refresh", params={"source": "uk"}).status_code == 202
    assert fake_ingest.done.wait(5)
    resp = client.post("/refresh", params={"source": "nope"})
    assert resp.status_code == 404 and f"available: {', '.join(ALL)}" in resp.json()["detail"]


def test_refresh_conflicts_while_a_refresh_is_running(client, fake_ingest):
    assert sched._refresh_guard.acquire(blocking=False)
    try:
        resp = client.post("/refresh")
    finally:
        sched._refresh_guard.release()
    assert resp.status_code == 409 and "already in progress" in resp.json()["detail"]
    assert fake_ingest.calls == []


def test_refresh_conflicts_with_a_run_in_another_process(client, fake_ingest):
    add_run(client.session_factory, status=RunStatus.running, started_ago=timedelta(minutes=2), finished=False)
    resp = client.post("/refresh")
    assert resp.status_code == 409 and "already in progress" in resp.json()["detail"]


def test_stale_running_row_does_not_block_refresh(client, fake_ingest):
    add_run(client.session_factory, status=RunStatus.running, started_ago=timedelta(hours=3), finished=False)
    assert client.post("/refresh").status_code == 202
    assert fake_ingest.done.wait(5)


def test_refresh_token_required_when_configured(session_factory, fake_ingest):
    with TestClient(create_app(settings(refresh_token="s3cret"), session_factory)) as c:
        assert c.post("/refresh").status_code == 401
        assert c.post("/refresh", headers={"X-Refresh-Token": "wrong"}).status_code == 401
        assert c.post("/refresh", headers={"X-Refresh-Token": "s3cret"}).status_code == 202
        assert fake_ingest.done.wait(5)


def test_shutdown_marks_in_flight_run_as_interrupted(session_factory, monkeypatch):
    from app import ingest as ingest_mod

    add_run(session_factory, status=RunStatus.running, started_ago=timedelta(seconds=5), finished=False)
    with session_factory() as s:
        run_id = s.query(IngestionRun.id).scalar()
    monkeypatch.setattr(ingest_mod, "_active_run_id", run_id)
    with TestClient(create_app(settings(), session_factory)):
        pass
    with session_factory() as s:
        run = s.get(IngestionRun, run_id)
        assert run.status is RunStatus.failed and "shut down" in run.error
