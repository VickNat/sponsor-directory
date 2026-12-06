"""Job alerts, the "New for you" inbox, and the private alert feed."""

from datetime import timedelta

from sqlalchemy import update

from app.models import JobAlert, UserPlan, WatchedCompany
from tests import test_me
from tests.test_me import NOW, as_user

client = test_me.client  # the signed-in fixture: two users, Stripe, two roles

EARLIER = NOW - timedelta(minutes=5)


def make_pro(session_factory, user_id="u1", days=30):
    with session_factory() as s:
        s.add(UserPlan(user_id=user_id, plan="pro", period_end=NOW + timedelta(days=days)))
        s.commit()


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
        ("GB", "“engineer” · UK · Says it sponsors", 0, "weekly")  # Free: weekly emails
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


def test_alerts_are_private_and_limited(client, session_factory):
    a = client.post("/me/alerts", json={}, headers=as_user()).json()
    assert a["label"] == "Anywhere · Can sponsor"
    assert client.get("/me/alerts").status_code == 401
    assert client.patch(f"/me/alerts/{a['id']}", json={"email": "off"}, headers=as_user("tok-2")).status_code == 404
    assert client.delete(f"/me/alerts/{a['id']}", headers=as_user("tok-2")).status_code == 404
    assert client.patch(f"/me/alerts/{a['id']}", json={"email": "off"}, headers=as_user()).json()["email"] == "off"
    assert client.patch(f"/me/alerts/{a['id']}", json={"email": "hourly"}, headers=as_user()).status_code == 422
    # Free: 3 alerts, weekly email.
    assert client.patch(f"/me/alerts/{a['id']}", json={"email": "daily"}, headers=as_user()).status_code == 403
    for i in range(2):
        assert client.post("/me/alerts", json={"q": f"role {i}"}, headers=as_user()).status_code == 200
    r = client.post("/me/alerts", json={"q": "one too many"}, headers=as_user())
    assert r.status_code == 409 and "Pro has 20" in r.json()["detail"]
    # Pro: 20, daily email.
    make_pro(session_factory)
    assert client.patch(f"/me/alerts/{a['id']}", json={"email": "daily"}, headers=as_user()).json()["email"] == "daily"
    for i in range(17):
        assert client.post("/me/alerts", json={"q": f"pro role {i}"}, headers=as_user()).status_code == 200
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

    make_pro(session_factory)  # daily emails
    alert = client.post("/me/alerts", json={"q": "engineer"}, headers=as_user()).json()
    assert alert["email"] == "daily"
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


def test_digest_free_is_weekly(client, session_factory):
    from app.config import Settings
    from app.digest import run_digest

    make_pro(session_factory, days=1)
    client.post("/me/alerts", json={"q": "engineer"}, headers=as_user())  # daily, while Pro
    with session_factory() as s:
        s.execute(update(JobAlert).values(created_at=NOW - timedelta(days=2)))
        s.commit()
        # Three days on the pass has ended: the daily alert waits for its weekly turn.
        assert run_digest(s, Settings(), really_send=False, now=NOW + timedelta(days=3)).due == 0
        assert run_digest(s, Settings(), really_send=False, now=NOW + timedelta(days=6)).due == 1


def test_plan_and_waitlist(client, session_factory):
    p = client.get("/me/plan", headers=as_user()).json()
    assert (p["plan"], p["limits"]["alerts"], p["limits"]["partners"], p["on_waitlist"]) == ("free", 3, True, False)
    assert client.post("/me/plan/waitlist", json={"country": "et"}, headers=as_user()).status_code == 204
    assert client.get("/me/plan", headers=as_user()).json()["on_waitlist"] is True
    make_pro(session_factory)
    p = client.get("/me/plan", headers=as_user()).json()
    assert (p["plan"], p["limits"]["csv_rows"], p["limits"]["partners"]) == ("pro", 10_000, False)
    assert client.get("/me/plan", headers=as_user("tok-2")).json()["plan"] == "free"


def test_watch_limit(client, session_factory):
    from app.models import CanonicalCompany

    with session_factory() as s:
        ids = []
        for i in range(11):
            c = CanonicalCompany(canonical_name=f"Co {i}", name_key=f"co {i}")
            s.add(c)
            s.flush()
            ids.append(c.id)
        s.commit()
    for cid in ids[:10]:
        assert client.put(f"/me/watching/{cid}", headers=as_user()).status_code == 204
    assert client.put(f"/me/watching/{ids[10]}", headers=as_user()).status_code == 409
    assert client.put(f"/me/watching/{ids[0]}", headers=as_user()).status_code == 204  # already watching: fine
    make_pro(session_factory)
    assert client.put(f"/me/watching/{ids[10]}", headers=as_user()).status_code == 204


def test_job_endpoints_and_role_filters(client):
    a = client.job["a"]
    r = client.get(f"/jobs/{a}")
    assert r.status_code == 200 and r.json()["title"] == "Backend Engineer" and "description" in r.json()
    assert client.get("/jobs/999999").status_code == 404
    assert client.get("/jobs/elsewhere").status_code == 200  # not swallowed by /jobs/{id}
    assert sorted(j["title"] for j in client.get("/sitemap/jobs").json()) == ["Backend Engineer", "Sales Manager"]
    # role_type/level are filled by the refresh; fixtures insert them blank, so filters match nothing yet
    assert client.get("/jobs", params={"sponsorship": "any", "role_type": "software"}).json()["total"] == 0
    assert client.get("/jobs", params={"role_type": "nonsense"}).status_code == 422


def test_one_per_company(client):
    r = client.get("/jobs", params={"sponsorship": "any", "one_per_company": "true"}).json()
    assert r["total"] == 1 and r["employers"] == 1  # Stripe's two roles collapse to its newest
    assert client.get("/jobs", params={"sponsorship": "any"}).json()["employers"] == 1
