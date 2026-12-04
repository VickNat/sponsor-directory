"""GET /jobs and open-role counts on company endpoints."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.config import Settings
from app.entities.seeds import load_seeds
from app.main import create_app
from app.models import CanonicalCompany, Job, JobBoard, utcnow


@pytest.fixture
def client(session_factory):
    now = utcnow()
    with session_factory() as s:
        load_seeds(s)
        ids = dict(s.execute(select(CanonicalCompany.canonical_name, CanonicalCompany.id)
                             .where(CanonicalCompany.canonical_name.in_(["Stripe", "Monzo", "SpaceX"]))).all())
        # Stripe can sponsor in GB and US, Monzo in GB only; SpaceX in the US.
        for name, where in (("Stripe", "GB,US"), ("Monzo", "GB"), ("SpaceX", "US")):
            s.execute(update(CanonicalCompany).where(CanonicalCompany.id == ids[name]).values(sponsor_countries=where))
        boards = {}
        for name in ids:
            b = JobBoard(company_id=ids[name], ats="greenhouse", board=name.lower())
            s.add(b)
            s.flush()
            boards[name] = b.id

        def job(name, ext, title, countries, days_ago, **kw):
            s.add(Job(board_id=boards[name], company_id=ids[name], external_id=ext, title=title, countries=countries,
                      location=kw.pop("location", ""), url=f"https://jobs.example/{ext}",
                      posted_at=now - timedelta(days=days_ago), first_seen=now, last_seen=now, **kw))

        job("Stripe", "s1", "Backend Engineer", "GB", 1, department="Engineering")
        job("Stripe", "s2", "Account Executive", "NL", 2)  # Stripe isn't licensed in NL
        job("Stripe", "s3", "Data Scientist", "US", 3, workplace="remote",
            salary_min=150000, salary_max=200000, salary_currency="USD", salary_interval="year")
        job("Monzo", "m1", "iOS Engineer", "GB", 4, sponsorship="offered", sponsorship_note="We can sponsor visas.",
            relocation=True)
        job("Monzo", "m2", "Platform Engineer", "GB,US", 5)  # Monzo licensed in GB only
        job("SpaceX", "x1", "Avionics Engineer", "US", 0, sponsorship="not_offered",
            sponsorship_note="Applicant must be a U.S. citizen.")
        s.commit()
    with TestClient(create_app(Settings(scheduler_enabled=False), session_factory)) as c:
        c.ids = ids
        yield c


def titles(resp) -> list[str]:
    assert resp.status_code == 200, resp.text
    return [i["title"] for i in resp.json()["items"]]


def test_default_is_licensed_and_not_refused_newest_first(client):
    # SpaceX's US-citizens-only role and Stripe's NL role (not licensed there) are left out.
    assert titles(client.get("/jobs")) == ["Backend Engineer", "Data Scientist", "iOS Engineer", "Platform Engineer"]
    body = client.get("/jobs").json()
    assert body["countries"] == {"GB": 3, "NL": 0, "DK": 0, "US": 1}
    assert body["totals"] == {"likely": 4, "offered": 1, "any": 6}
    plat = next(i for i in body["items"] if i["title"] == "Platform Engineer")
    assert (plat["countries"], plat["licensed_in"]) == (["GB", "US"], ["GB"])
    assert client.get("/jobs").headers["cache-control"].startswith("public")


def test_country_uses_the_licence_in_that_country(client):
    assert titles(client.get("/jobs", params={"country": "US"})) == ["Data Scientist"]  # not Monzo's GB,US role
    assert titles(client.get("/jobs", params={"country": "US", "sponsorship": "any"})) == \
        ["Avionics Engineer", "Data Scientist", "Platform Engineer"]


def test_offered_any_and_other_filters(client):
    assert titles(client.get("/jobs", params={"sponsorship": "offered"})) == ["iOS Engineer"]
    assert len(titles(client.get("/jobs", params={"sponsorship": "any"}))) == 6
    assert titles(client.get("/jobs", params={"remote": "true"})) == ["Data Scientist"]
    assert titles(client.get("/jobs", params={"relocation": "true"})) == ["iOS Engineer"]
    assert titles(client.get("/jobs", params={"q": "engineer", "company": client.ids["Monzo"]})) == \
        ["iOS Engineer", "Platform Engineer"]
    assert titles(client.get("/jobs", params={"q": "stripe", "sponsorship": "any"})) == \
        ["Backend Engineer", "Account Executive", "Data Scientist"]  # company name matches too
    assert titles(client.get("/jobs", params={"segment": "fintech"})) == \
        ["Backend Engineer", "Data Scientist", "iOS Engineer", "Platform Engineer"]
    assert client.get("/jobs", params={"sponsorship": "maybe"}).status_code == 422


def test_job_shape(client):
    item = next(i for i in client.get("/jobs").json()["items"] if i["title"] == "Data Scientist")
    assert item["salary"] == {"min": 150000, "max": 200000, "currency": "USD", "interval": "year"}
    assert item["workplace"] == "remote" and item["url"] == "https://jobs.example/s3"
    assert item["company"] == {"id": client.ids["Stripe"], "name": "Stripe", "is_tech": True, "segment": "fintech"}
    ios = next(i for i in client.get("/jobs").json()["items"] if i["title"] == "iOS Engineer")
    assert (ios["sponsorship"], ios["sponsorship_note"], ios["relocation"]) == ("offered", "We can sponsor visas.", True)


def test_pagination(client):
    p2 = client.get("/jobs", params={"page_size": 3, "page": 2}).json()
    assert (p2["total"], p2["pages"], [i["title"] for i in p2["items"]]) == (4, 2, ["Platform Engineer"])


def test_open_roles_on_company_endpoints(client):
    stripe = client.ids["Stripe"]
    assert client.get(f"/companies/{stripe}").json()["open_roles"] == 3
    items = client.get("/companies", params={"scope": "notable", "q": "monzo"}).json()["items"]
    assert next(i for i in items if i["name"] == "Monzo")["open_roles"] == 2


def test_careers_elsewhere_lists_sponsors_without_a_board(client, session_factory):
    with session_factory() as s:
        s.execute(update(CanonicalCompany).where(CanonicalCompany.canonical_name.in_(["Google", "Revolut"]))
                  .values(sponsor_countries="GB"))
        s.commit()
    names = [c["name"] for c in client.get("/jobs/elsewhere").json()]
    assert "Google" in names and "Revolut" in names
    assert not {"Stripe", "Monzo", "SpaceX"} & set(names)  # their roles are on /jobs already
    google = next(c for c in client.get("/jobs/elsewhere").json() if c["name"] == "Google")
    assert google["careers_url"].startswith("https://") and google["countries"] == ["GB"]
    assert "Google" not in [c["name"] for c in client.get("/jobs/elsewhere", params={"country": "NL"}).json()]
    assert [c["name"] for c in client.get("/jobs/elsewhere", params={"segment": "fintech"}).json()] == ["Revolut"]


def test_companies_sorted_by_open_roles(client):
    items = client.get("/companies", params={"scope": "notable", "sort": "roles", "page_size": 3}).json()["items"]
    assert [(i["name"], i["open_roles"]) for i in items] == [("Stripe", 3), ("Monzo", 2), ("SpaceX", 1)]
