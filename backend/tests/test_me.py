"""Signed-in features: saved roles with status and notes, hidden roles, watched companies."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, text

from app.config import Settings
from app.jobs.refresh import forget_jobs
from app.main import create_app
from app.models import CanonicalCompany, Job, JobBoard, utcnow

NOW = utcnow()


@pytest.fixture
def client(session_factory):
    with session_factory() as s:
        for uid, token in (("u1", "tok-1"), ("u2", "tok-2")):
            s.execute(text("INSERT INTO auth_user (id, name, email, email_verified, created_at, updated_at) "
                           "VALUES (:id, :id, :email, 1, :t, :t)"), {"id": uid, "email": f"{uid}@example.com", "t": NOW.isoformat()})
            s.execute(text("INSERT INTO auth_session (id, user_id, token, expires_at, created_at, updated_at) "
                           "VALUES (:sid, :id, :token, :exp, :t, :t)"),
                      {"sid": "s-" + uid, "id": uid, "token": token,
                       "exp": (NOW + timedelta(days=1)).isoformat(), "t": NOW.isoformat()})
        c = CanonicalCompany(canonical_name="Stripe", name_key="stripe", sponsor_countries="GB,US", seed_key="stripe")
        s.add(c)
        s.flush()
        b = JobBoard(company_id=c.id, ats="greenhouse", board="stripe")
        s.add(b)
        s.flush()
        for ext, title in (("a", "Backend Engineer"), ("b", "Sales Manager")):
            s.add(Job(board_id=b.id, company_id=c.id, external_id=ext, title=title, countries="GB", location="London",
                      url=f"https://stripe.com/jobs/{ext}", sponsorship="offered", first_seen=NOW, last_seen=NOW))
        s.commit()
        ids = dict(s.execute(text("SELECT external_id, id FROM jobs")).all())
        company_id = c.id
    with TestClient(create_app(Settings(scheduler_enabled=False), session_factory)) as client:
        client.job = ids
        client.company_id = company_id
        yield client


def as_user(token="tok-1"):
    return {"Authorization": f"Bearer {token}"}


def test_everything_needs_a_session(client):
    for method, path in (("get", "/me/saved"), ("post", f"/me/saved/{client.job['a']}"), ("get", "/me/watching"),
                         ("get", "/me/marks")):
        assert getattr(client, method)(path).status_code == 401


def test_save_track_and_remove(client):
    r = client.post(f"/me/saved/{client.job['a']}", headers=as_user())
    assert r.status_code == 200 and r.headers["cache-control"] == "private, no-store"
    saved = r.json()
    assert (saved["title"], saved["company_name"], saved["status"], saved["open"], saved["countries"]) == \
        ("Backend Engineer", "Stripe", "saved", True, ["GB"])
    assert client.post(f"/me/saved/{client.job['a']}", headers=as_user()).json()["id"] == saved["id"]  # idempotent

    r = client.patch(f"/me/saved/{saved['id']}", json={"status": "applied", "notes": "  Referred by Sam  "}, headers=as_user())
    body = r.json()
    assert (body["status"], body["notes"]) == ("applied", "Referred by Sam") and body["applied_at"]
    assert client.patch(f"/me/saved/{saved['id']}", json={"status": "ghosted"}, headers=as_user()).status_code == 422

    assert [s["title"] for s in client.get("/me/saved", headers=as_user()).json()] == ["Backend Engineer"]
    assert client.get("/me/saved", headers=as_user("tok-2")).json() == []  # other people see nothing
    assert client.patch(f"/me/saved/{saved['id']}", json={"notes": "x"}, headers=as_user("tok-2")).status_code == 404
    assert client.delete(f"/me/saved/{saved['id']}", headers=as_user("tok-2")).status_code == 404

    assert client.delete(f"/me/saved/{saved['id']}", headers=as_user()).status_code == 204
    assert client.get("/me/saved", headers=as_user()).json() == []


def test_saved_role_survives_being_filled(client, session_factory):
    saved = client.post(f"/me/saved/{client.job['b']}", headers=as_user()).json()
    with session_factory() as s:  # the board dropped it: the refresh forgets it, then deletes it
        forget_jobs(s, Job.id == client.job["b"])
        s.execute(delete(Job).where(Job.id == client.job["b"]))
        s.commit()
    (entry,) = client.get("/me/saved", headers=as_user()).json()
    assert (entry["id"], entry["job_id"], entry["open"], entry["title"]) == (saved["id"], None, False, "Sales Manager")
    assert client.post(f"/me/saved/{client.job['b']}", headers=as_user()).status_code == 404  # can't save it again


def test_hide_and_marks(client):
    a, b = client.job["a"], client.job["b"]
    assert client.post(f"/me/hidden/{b}", headers=as_user()).status_code == 204
    assert client.post(f"/me/hidden/{b}", headers=as_user()).status_code == 204  # idempotent
    client.post(f"/me/saved/{a}", headers=as_user())
    client.put(f"/me/watching/{client.company_id}", headers=as_user())
    hidden = client.get("/me/hidden", headers=as_user()).json()
    assert [(h["job_id"], h["company_id"]) for h in hidden] == [(b, client.company_id)] and hidden[0]["title"]
    m = client.get("/me/marks", params={"jobs": f"{a},{b},999", "companies": str(client.company_id)}, headers=as_user()).json()
    assert list(m["saved"]) == [str(a)] and m["hidden"] == [b] and m["watched"] == [client.company_id]
    # Saving a hidden role unhides it.
    client.post(f"/me/saved/{b}", headers=as_user())
    assert client.get("/me/hidden", headers=as_user()).json() == []
    assert client.delete(f"/me/hidden/{b}", headers=as_user()).status_code == 204


def test_watch_companies(client):
    cid = client.company_id
    assert client.put(f"/me/watching/{cid}", headers=as_user()).status_code == 204
    assert client.put(f"/me/watching/{cid}", headers=as_user()).status_code == 204  # idempotent
    (w,) = client.get("/me/watching", headers=as_user()).json()
    assert (w["id"], w["name"], w["countries"], w["open_roles"]) == (cid, "Stripe", ["GB", "US"], 2)
    assert client.put("/me/watching/999999", headers=as_user()).status_code == 404
    assert client.delete(f"/me/watching/{cid}", headers=as_user()).status_code == 204
    assert client.get("/me/watching", headers=as_user()).json() == []
