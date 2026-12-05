"""Job alerts, the "New for you" inbox, and the private alert feed."""

from datetime import timedelta

from sqlalchemy import update

from app.models import JobAlert, WatchedCompany
from tests import test_me
from tests.test_me import NOW, as_user

client = test_me.client  # the signed-in fixture: two users, Stripe, two roles

EARLIER = NOW - timedelta(minutes=5)


def _rewind(session_factory, model):
    with session_factory() as s:
        s.execute(update(model).values(seen_at=EARLIER))
        s.commit()


def test_alerts_inbox_and_feed(client, session_factory):
    search = {"q": "engineer", "country": "gb", "sponsorship": "offered"}
    r = client.post("/me/alerts", json=search, headers=as_user())
    assert r.status_code == 200 and r.headers["cache-control"] == "private, no-store"
    alert = r.json()
    assert (alert["country"], alert["label"], alert["new"], alert["email"]) == \
        ("GB", "“engineer” · UK · Says it sponsors", 0, "daily")
    assert client.post("/me/alerts", json=search, headers=as_user()).json()["id"] == alert["id"]  # no duplicates

    # Roles first seen after the alert was last looked at are new; only matching ones count.
    _rewind(session_factory, JobAlert)
    client.put(f"/me/watching/{client.company_id}", headers=as_user())
    _rewind(session_factory, WatchedCompany)
    box = client.get("/me/inbox", headers=as_user()).json()
    assert box["new"] == 3
    assert [i["title"] for i in box["alerts"][0]["items"]] == ["Backend Engineer"]
    assert box["companies"][0]["company"]["name"] == "Stripe" and box["companies"][0]["new"] == 2
    assert client.get("/me/inbox/count", headers=as_user()).json() == {"new": 3}
    assert client.get("/me/inbox/count", headers=as_user("tok-2")).json() == {"new": 0}

    # Not interested never counts.
    client.post(f"/me/hidden/{client.job['a']}", headers=as_user())
    assert client.get("/me/inbox/count", headers=as_user()).json() == {"new": 1}
    client.delete(f"/me/hidden/{client.job['a']}", headers=as_user())

    # Looking at one group clears it; no body clears everything.
    assert client.post("/me/inbox/seen", json={"alert_id": alert["id"]}, headers=as_user()).status_code == 204
    assert client.get("/me/inbox/count", headers=as_user()).json() == {"new": 2}
    client.post("/me/inbox/seen", json={}, headers=as_user())
    assert client.get("/me/inbox/count", headers=as_user()).json() == {"new": 0}

    # The feed needs only the token, and lists matching roles whether or not they're "new".
    feed = client.get(f"/feeds/alerts/{alert['token']}").json()
    assert feed["label"] == alert["label"] and [i["title"] for i in feed["items"]] == ["Backend Engineer"]
    assert client.get("/feeds/alerts/not-a-real-token-at-all").status_code == 404

    assert client.post(f"/alerts/{alert['token']}/unsubscribe").status_code == 204
    assert client.get("/me/alerts", headers=as_user()).json()[0]["email"] == "off"


def test_alerts_are_private_and_limited(client):
    a = client.post("/me/alerts", json={}, headers=as_user()).json()
    assert a["label"] == "Anywhere · Can sponsor"
    assert client.get("/me/alerts").status_code == 401
    assert client.patch(f"/me/alerts/{a['id']}", json={"email": "weekly"}, headers=as_user("tok-2")).status_code == 404
    assert client.delete(f"/me/alerts/{a['id']}", headers=as_user("tok-2")).status_code == 404
    assert client.patch(f"/me/alerts/{a['id']}", json={"email": "weekly"}, headers=as_user()).json()["email"] == "weekly"
    assert client.patch(f"/me/alerts/{a['id']}", json={"email": "hourly"}, headers=as_user()).status_code == 422
    for i in range(19):
        assert client.post("/me/alerts", json={"q": f"role {i}"}, headers=as_user()).status_code == 200
    assert client.post("/me/alerts", json={"q": "one too many"}, headers=as_user()).status_code == 409
    assert client.delete(f"/me/alerts/{a['id']}", headers=as_user()).status_code == 204
    assert len(client.get("/me/alerts", headers=as_user()).json()) == 19


def test_jobs_since(client):
    r = client.get("/jobs", params={"sponsorship": "any"}).json()
    assert r["total"] == 2 and r["items"][0]["first_seen"]
    later = (NOW + timedelta(minutes=1)).isoformat()
    assert client.get("/jobs", params={"sponsorship": "any", "since": later}).json()["total"] == 0


def test_digest(client, session_factory):
    import httpx

    from app.config import Settings
    from app.digest import run_digest

    alert = client.post("/me/alerts", json={"q": "engineer"}, headers=as_user()).json()
    with session_factory() as s:  # made a day ago, so a daily email is due; the Stripe roles are newer
        s.execute(update(JobAlert).values(created_at=NOW - timedelta(days=1)))
        s.commit()
    later = NOW + timedelta(minutes=1)

    with session_factory() as s:
        assert run_digest(s, Settings(), really_send=False, now=later).emails == 1  # dry run writes nothing
        assert s.get(JobAlert, alert["id"]).emailed_at is None

    sent = []

    def ok(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"id": "x"})

    settings = Settings(resend_api_key="re_test", email_from="Landfall <alerts@example.test>",
                        site_url="https://example.test")
    with session_factory() as s, httpx.Client(transport=httpx.MockTransport(ok)) as http:
        r = run_digest(s, settings, really_send=True, http=http, now=later)
        assert (r.due, r.sent, r.failed) == (1, 1, 0)
    body = sent[0].read().decode()
    assert "u1@example.com" in body and "Backend Engineer" in body and "Sales Manager" not in body
    assert f"/alerts/unsubscribe/{alert['token']}" in body and "since=" in body
    with session_factory() as s:  # not due again for a day
        assert run_digest(s, settings, really_send=True, http=None, now=later + timedelta(hours=1)).due == 0
