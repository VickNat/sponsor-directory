"""HTTP API over ingested data (runs on SQLite FTS5 by default, pg_trgm with TEST_POSTGRES_URL)."""

import pytest
from fastapi.testclient import TestClient

from app.api.routes import get_session
from app.ingest import ingest
from app.main import create_app
from app.models import IngestionRun, RunStatus
from tests.helpers import ListSource, day, rec

GBM = "Global Business Mobility: Senior or Specialist Worker"

DAY0 = [
    rec("Acme Ltd"),
    rec("Bigacme Holdings", city="Manchester", region="Greater Manchester"),
    rec("Globex Corporation"),
    rec("Globex Corporation", route=GBM),
    rec("Globex Corporation", city="Bristol"),
    rec("Initech Ltd", city="Leeds", region="West Yorkshire", route="Creative Worker"),
    rec('O\'Brien & Sons "Quoted" Ltd', city="Belfast"),
    rec("Microsoft Limited", city="Reading", region="Berkshire"),
]
DAY1 = [r for r in DAY0 if r.name != "Initech Ltd"] + [
    rec("Hooli Ltd", city="Cambridge", route="Scale-up"),
    rec("Acme Ltd", route="Creative Worker"),
]


@pytest.fixture
def client(session_factory):
    ingest(ListSource(DAY0), session_factory=session_factory, now=day(0))
    ingest(ListSource(DAY1), session_factory=session_factory, now=day(1))

    def override():
        with session_factory() as s:
            yield s

    app = create_app()
    app.dependency_overrides[get_session] = override
    with TestClient(app) as c:
        c.session_factory = session_factory
        yield c


def names(resp) -> list[str]:
    assert resp.status_code == 200, resp.text
    return [i["name"] for i in resp.json()["items"]]


# -- /companies ----------------------------------------------------------------------------------


def test_default_listing_is_active_companies_by_name(client):
    body = client.get("/companies").json()
    assert body["total"] == 7 and body["pages"] == 1 and body["page"] == 1
    assert [i["name"] for i in body["items"]] == [
        "Acme Ltd", "Bigacme Holdings", "Globex Corporation", "Globex Corporation",
        "Hooli Ltd", "Microsoft Limited", 'O\'Brien & Sons "Quoted" Ltd',
    ]
    acme = body["items"][0]
    assert acme["country"] == "GB" and acme["status"] == "active"
    assert acme["source_url"] == "https://example.org/register"
    assert {l["visa_route"] for l in acme["licences"]} == {"Skilled Worker", "Creative Worker"}
    assert acme["licences"][0]["rating"] == "A"


def test_pagination(client):
    body = client.get("/companies", params={"page_size": 2, "page": 2}).json()
    assert (body["total"], body["pages"], body["page_size"]) == (7, 4, 2)
    assert [i["name"] for i in body["items"]] == ["Globex Corporation", "Globex Corporation"]
    assert client.get("/companies", params={"page": 99}).json()["items"] == []
    assert client.get("/companies", params={"page_size": 500}).status_code == 422


def test_name_search_is_substring_case_insensitive_and_prefix_first(client):
    assert names(client.get("/companies", params={"q": "ACME"})) == ["Acme Ltd", "Bigacme Holdings"]
    assert names(client.get("/companies", params={"q": "soft"})) == ["Microsoft Limited"]
    assert names(client.get("/companies", params={"q": "  globex   corp "})) == ["Globex Corporation"] * 2


def test_short_query_falls_back_to_like(client):
    assert names(client.get("/companies", params={"q": "ac"})) == ["Acme Ltd", "Bigacme Holdings"]
    assert names(client.get("/companies", params={"q": "MI"})) == ["Microsoft Limited"]


@pytest.mark.parametrize("q", ['"Quoted"', "o'brien", "& sons", 'quoted" OR "acme', "%", "_"])
def test_special_characters_are_literal(client, q):
    resp = client.get("/companies", params={"q": q})
    expected = [] if q in ("%", "_", 'quoted" OR "acme') else ['O\'Brien & Sons "Quoted" Ltd']
    assert names(resp) == expected


def test_location_matches_city_or_region(client):
    assert names(client.get("/companies", params={"location": "manchester"})) == ["Bigacme Holdings"]
    assert names(client.get("/companies", params={"location": "berk"})) == ["Microsoft Limited"]
    assert names(client.get("/companies", params={"location": "bristol", "q": "globex"})) == [
        "Globex Corporation"]


def test_visa_route_filter(client):
    assert names(client.get("/companies", params={"visa_route": GBM})) == ["Globex Corporation"]
    assert names(client.get("/companies", params={"visa_route": "Creative Worker"})) == ["Acme Ltd"]
    assert names(client.get("/companies", params={"visa_route": "Creative Worker", "status": "all"})) == [
        "Acme Ltd", "Initech Ltd"]


def test_status_filter_and_removed_licences(client):
    body = client.get("/companies", params={"status": "removed"}).json()
    [initech] = body["items"]
    assert (initech["name"], initech["status"]) == ("Initech Ltd", "removed")
    assert initech["removed_at"].startswith("2026-11-02")
    assert [(l["visa_route"], l["status"]) for l in initech["licences"]] == [("Creative Worker", "removed")]
    assert client.get("/companies", params={"status": "all"}).json()["total"] == 8
    assert client.get("/companies", params={"status": "bogus"}).status_code == 422


def test_country_filter(client):
    assert client.get("/companies", params={"country": "gb"}).json()["total"] == 7
    assert client.get("/companies", params={"country": "US"}).json()["total"] == 0
    assert client.get("/companies", params={"country": "GBR"}).status_code == 422


def test_search_index_follows_updates(client):
    moved = [r if r.name != "Bigacme Holdings" else rec("Bigacme Holdings", city="Manchester",
                                                          region="Lancashire") for r in DAY1]
    ingest(ListSource(moved), session_factory=client.session_factory, now=day(2))
    assert names(client.get("/companies", params={"location": "greater"})) == []
    assert names(client.get("/companies", params={"location": "lancashire"})) == ["Bigacme Holdings"]
    assert names(client.get("/companies", params={"q": "bigacme"})) == ["Bigacme Holdings"]  # no dupes


# -- /stats --------------------------------------------------------------------------------------


def test_stats(client):
    body = client.get("/stats").json()
    assert body["companies"] == {"active": 7, "removed": 1, "total": 8}
    assert body["licences"] == {"active": 9, "removed": 1, "total": 10}
    assert body["by_country"] == [{"country": "GB", "active": 7, "removed": 1, "total": 8}]
    routes = {r["visa_route"]: r["companies"] for r in body["by_visa_route"]}
    assert routes == {"Skilled Worker": 6, GBM: 1, "Creative Worker": 1, "Scale-up": 1}
    assert body["by_visa_route"][0]["visa_route"] == "Skilled Worker"  # most common first


# -- /changes ------------------------------------------------------------------------------------


def test_changes_since_date(client):
    body = client.get("/changes", params={"since": "2026-11-02"}).json()
    assert body["counts"] == {"added": 1, "removed": 1}
    assert [(c["kind"], c["company"]["name"]) for c in body["added"]] == [("added", "Hooli Ltd")]
    assert [(c["kind"], c["company"]["name"], c["company"]["status"]) for c in body["removed"]] == [
        ("removed", "Initech Ltd", "removed")]
    assert body["since"].startswith("2026-11-02T00:00:00")


def test_changes_licence_level(client):
    body = client.get("/changes", params={"since": "2026-11-01T00:00:00Z", "entity": "licence"}).json()
    assert [(c["company"]["name"], c["visa_route"]) for c in body["added"]] == [("Acme Ltd", "Creative Worker")]
    assert body["removed"] == []


def test_changes_window_and_validation(client):
    assert client.get("/changes", params={"since": "2026-11-03"}).json()["counts"] == {"added": 0, "removed": 0}
    assert client.get("/changes").status_code == 200  # defaults to the last 7 days
    assert client.get("/changes", params={"since": "last tuesday"}).status_code == 422
    assert client.get("/changes", params={"since": "2026-11-01", "limit": 0}).json()["added"] == []


def test_baseline_run_produces_no_changes(session_factory):
    ingest(ListSource(DAY0), session_factory=session_factory, now=day(0))
    def override():
        with session_factory() as s:
            yield s

    app = create_app()
    app.dependency_overrides[get_session] = override
    with TestClient(app) as c:
        assert c.get("/changes", params={"since": "2026-01-01"}).json()["counts"] == {"added": 0, "removed": 0}


# -- /health/ingestion ---------------------------------------------------------------------------


def test_ingestion_health_reports_last_run_and_last_success(client):
    def uk_health():
        return next(x for x in client.get("/health/ingestion").json()["sources"] if x["source"] == "uk")

    assert uk_health()["last_run"] is None  # uk never ran
    with client.session_factory() as s:
        s.add_all([
            IngestionRun(source="uk", started_at=day(5), finished_at=day(5), status=RunStatus.success,
                         rows_fetched=100, added=3, removed=1, source_published_at=day(4)),
            IngestionRun(source="uk", started_at=day(6), finished_at=day(6), status=RunStatus.failed,
                         rows_fetched=0, added=0, removed=0, error="HealthCheckFailed: source returned 0 rows"),
        ])
        s.commit()
    uk = uk_health()
    assert (uk["source"], uk["country"], uk["healthy"]) == ("uk", "GB", False)
    assert uk["last_run"]["status"] == "failed" and "0 rows" in uk["last_run"]["error"]
    assert uk["last_success"]["rows_fetched"] == 100
    assert uk["last_success"]["source_published_at"].startswith("2026-11-05")
    assert client.get("/health").json() == {"status": "ok"}
