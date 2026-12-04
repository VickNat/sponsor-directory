"""GET /new-sponsors: employers newly licensed on a register, grouped by canonical company."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.models import (
    CanonicalCompany,
    ChangeEntity,
    ChangeEvent,
    ChangeKind,
    Company,
    CompanyList,
    CompanySourceLink,
    IngestionRun,
    Licence,
    RunStatus,
    Status,
    utcnow,
)

NOW = utcnow()
RECENT = NOW - timedelta(days=2)  # inside the default 7-day window
OLD = NOW - timedelta(days=60)


@pytest.fixture
def client(session_factory):
    with session_factory() as s:
        run = IngestionRun(source="uk", started_at=RECENT, finished_at=RECENT, status=RunStatus.success)
        s.add(run)
        s.flush()

        def canonical(name, *, tech=False, lists=(), careers=None, countries="GB"):
            c = CanonicalCompany(canonical_name=name, name_key=name.lower(), is_tech=tech,
                                 tech_segment="software" if tech else None, careers_url=careers,
                                 sponsor_countries=countries, seed_key=name.lower() if lists else None)
            s.add(c)
            s.flush()
            s.add_all(CompanyList(company_id=c.id, list_key=k) for k in lists)
            return c

        def record(c, name, *, country="GB", first_seen=RECENT, status=Status.active, removed_at=None,
                   event=None, routes=("Skilled Worker",)):
            r = Company(source="uk", country=country, name=name, name_key=name.lower(),
                        city_key=str(len(name)), source_url="https://example.gov", first_seen=first_seen,
                        last_seen=NOW, status=status, removed_at=removed_at)
            s.add(r)
            s.flush()
            s.add(CompanySourceLink(company_id=c.id, source_company_id=r.id, method="exact"))
            s.add_all(Licence(company_id=r.id, visa_route=v, first_seen=first_seen, last_seen=NOW) for v in routes)
            if event:
                s.add(ChangeEvent(run_id=run.id, company_id=r.id, entity=ChangeEntity.company,
                                  kind=event, occurred_at=RECENT))
            return r

        # Brand-new, well-known tech company.
        stripe = canonical("Stripe", tech=True, lists=("tech",), careers="https://stripe.com/jobs")
        record(stripe, "Stripe Payments UK Ltd", event=ChangeKind.added)
        # Small new employer, in two countries.
        acme = canonical("Acme Bakery", countries="GB,NL")
        record(acme, "Acme Bakery Ltd", event=ChangeKind.added)
        record(acme, "Acme Bakery BV", country="NL", event=ChangeKind.added, routes=("Highly skilled migrant",))
        # Was on the register, dropped, now back.
        record(canonical("Phoenix Ltd"), "Phoenix Ltd", first_seen=OLD, event=ChangeKind.readded)
        # An extra entry for a company already licensed in the UK: not a new sponsor.
        google = canonical("Google", tech=True, lists=("tech",))
        record(google, "Google UK Ltd", first_seen=OLD)
        record(google, "Google Payment Ltd", event=ChangeKind.added)
        # A renamed entity: the old one was current when the window began.
        renamed = canonical("Renamed Co")
        record(renamed, "Old Name Ltd", first_seen=OLD, status=Status.removed, removed_at=RECENT)
        record(renamed, "Renamed Co Ltd", event=ChangeKind.added)
        # Added, then dropped again within the window: can't sponsor now.
        record(canonical("Flicker Ltd"), "Flicker Ltd", status=Status.removed, removed_at=NOW,
               event=ChangeKind.added)
        # A new record for a company whose earlier UK entry was removed long ago: returning.
        old_timer = canonical("Old Timer")
        record(old_timer, "Old Timer Ltd", first_seen=OLD, status=Status.removed,
               removed_at=OLD + timedelta(days=5))
        record(old_timer, "Old Timer Group Ltd", event=ChangeKind.added)
        s.commit()
    with TestClient(create_app(Settings(scheduler_enabled=False), session_factory)) as c:
        yield c


def test_new_sponsors_groups_and_classifies(client):
    resp = client.get("/new-sponsors")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [s["name"] for s in body["notable"]] == ["Stripe"]
    stripe = body["notable"][0]
    assert stripe["careers_url"] == "https://stripe.com/jobs" and stripe["segment"] == "software"
    assert [(e["country"], e["status"], e["routes"]) for e in stripe["added"]] == [("GB", "new", ["Skilled Worker"])]

    others = {s["name"]: {e["country"]: e["status"] for e in s["added"]} for s in body["others"]}
    assert others == {
        "Acme Bakery": {"GB": "new", "NL": "new"},
        "Phoenix Ltd": {"GB": "returning"},
        "Old Timer": {"GB": "returning"},
    }
    assert body["total"] == 4 and body["others_total"] == 3
    assert body["by_country"] == {"GB": 4, "NL": 1}
    assert resp.headers["cache-control"].startswith("public")


def test_new_sponsors_filters_and_limits(client):
    nl = client.get("/new-sponsors", params={"country": "NL"}).json()
    assert (nl["total"], [s["name"] for s in nl["others"]], nl["notable"]) == (1, ["Acme Bakery"], [])
    limited = client.get("/new-sponsors", params={"limit": 1}).json()
    assert len(limited["others"]) == 1 and limited["others_total"] == 3
    # Nothing in the last day: the events are two days old.
    assert client.get("/new-sponsors", params={"days": 1}).json()["total"] == 0
    assert client.get("/new-sponsors", params={"days": 91}).status_code == 422
