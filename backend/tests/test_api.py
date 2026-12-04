"""HTTP API over ingested data (runs on SQLite FTS5 by default, pg_trgm with TEST_POSTGRES_URL).

The world: the real seed lists, a small UK register over two days, a small NL register, mapping
onto canonical companies, and USCIS volumes for three seed companies.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.api.deps import get_session
from app.entities.mapping import map_registers
from app.entities.seeds import load_seeds
from app.ingest import ingest
from app.main import create_app
from app.models import (
    CanonicalCompany,
    IngestionRun,
    RunStatus,
    USCISPetitioner,
    USCISPetitionerYear,
)
from app.us import uscis
from tests.helpers import ListSource, day, rec

GBM = "Global Business Mobility: Senior or Specialist Worker"
NL_WORK = "Recognised sponsor: work"
OBRIEN = 'O\'Brien & Sons "Quoted" Ltd'


class NLList(ListSource, register=False):
    key = "nltest"
    country = "NL"


DAY0 = [
    rec("Acme Ltd"),
    rec("Bigacme Holdings", city="Manchester", region="Greater Manchester"),
    rec("Globex Corporation"),
    rec("Globex Corporation", route=GBM),
    rec("Globex Corporation", city="Bristol"),
    rec("Initech Ltd", city="Leeds", region="West Yorkshire", route="Creative Worker"),
    rec(OBRIEN, city="Belfast"),
    rec("Microsoft Limited", city="Reading", region="Berkshire"),  # -> seed "Microsoft"
    rec("Google (UK) Limited"),  # -> seed "Google"
    rec("Google (UK) Limited", route=GBM),
]
DAY1 = [r for r in DAY0 if r.name != "Initech Ltd"] + [
    rec("Hooli Ltd", city="Cambridge", route="Scale-up"),
    rec("Acme Ltd", route="Creative Worker"),
]
NL = [
    rec("Google Netherlands B.V.", city=None, country="NL", registration_id="34198589", route=NL_WORK),
    rec("Acme Widgets B.V.", city=None, country="NL", registration_id="00012345", route=NL_WORK),
]
# company -> [(filing name, state, {fiscal year: (new approvals, total approvals, denials)})]
US = {
    "Google": [("GOOGLE LLC", "CA", {2023: (1263, 5465, 60), 2024: (1051, 5364, 65)}),
               ("GOOGLE PUBLIC SECTOR LLC", "VA", {2023: (0, 0, 0), 2024: (5, 10, 0)})],
    "Apple": [("APPLE INC", "CA", {2023: (1500, 2500, 8), 2024: (864, 1800, 5)})],
    "Microsoft": [("MICROSOFT CORPORATION", "WA", {2023: (0, 0, 0), 2024: (0, 0, 0)})],
}
ACTIVE = ["Apple", "Google", "Microsoft",  # seed companies first, then by name
          "Acme Ltd", "Acme Widgets B.V.", "Bigacme Holdings", "Globex Corporation", "Hooli Ltd",
          OBRIEN]


def seed_id(s, name: str) -> int:
    return s.scalar(select(CanonicalCompany.id).where(
        CanonicalCompany.canonical_name == name, CanonicalCompany.seed_key.is_not(None)))


def add_us_volumes(s) -> None:
    for company, petitioners in US.items():
        cid = seed_id(s, company)
        for name, state, years in petitioners:
            p = USCISPetitioner(company_id=cid, name=name, state=state, method="exact",
                                discovered_from="test")
            s.add(p)
            s.flush()
            s.add_all(USCISPetitionerYear(petitioner_id=p.id, fiscal_year=fy, approvals_new=new,
                                          approvals_total=total, denials_total=denied,
                                          fetched_at=day(1))
                      for fy, (new, total, denied) in years.items())
    s.flush()


@pytest.fixture
def client(session_factory):
    with session_factory() as s:
        load_seeds(s)
        s.commit()
    ingest(ListSource(DAY0), session_factory=session_factory, now=day(0))
    ingest(NLList(NL), session_factory=session_factory, now=day(0))
    ingest(ListSource(DAY1), session_factory=session_factory, now=day(1))
    with session_factory() as s:
        map_registers(s)
        add_us_volumes(s)
        uscis.rebuild_us_signals(s)
        s.commit()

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


def company(client, name: str) -> int:
    """Id of the canonical company called `name` (from the listing, so it must be listed)."""
    [item] = [i for i in client.get("/companies", params={"q": name, "status": "all",
                                                         "page_size": 100}).json()["items"]
              if i["name"] == name]
    return item["id"]


# -- GET /companies ------------------------------------------------------------------------------


def test_default_listing_is_sponsoring_companies_seeded_first(client):
    body = client.get("/companies").json()
    assert [i["name"] for i in body["items"]] == ACTIVE
    assert (body["total"], body["pages"], body["page"], body["us_year"]) == (9, 1, 1, 2024)
    google = body["items"][1]
    assert google["countries"] == ["GB", "NL", "US"] and google["status"] == "active"
    assert google["lists"] == ["sp500", "tech"] and google["is_tech"] is True
    assert (google["hq_country"], google["hq_region"]) == ("US", "CA")
    assert google["locations"] == ["London"]
    # both filing names summed
    assert google["us"] == {"year": 2024, "approvals_new": 1056, "approvals_total": 5374,
                            "denials_total": 65}
    microsoft = body["items"][2]
    assert microsoft["countries"] == ["GB"]  # filed, but no US approvals
    assert microsoft["us"]["approvals_new"] == 0
    globex = next(i for i in body["items"] if i["name"] == "Globex Corporation")
    assert globex["locations"] == ["Bristol", "London"]  # two sites, one company
    assert globex["routes"] == [GBM, "Skilled Worker"]
    assert google["routes"] == [GBM, NL_WORK, "Skilled Worker"]  # across registers
    assert body["items"][0]["routes"] == []  # Apple: US only
    assert globex["us"] is None and globex["lists"] == [] and globex["is_tech"] is False


def test_pagination(client):
    body = client.get("/companies", params={"page_size": 2, "page": 2}).json()
    assert (body["total"], body["pages"], body["page_size"]) == (9, 5, 2)
    assert [i["name"] for i in body["items"]] == ["Microsoft", "Acme Ltd"]
    past_end = client.get("/companies", params={"page": 99}).json()
    assert past_end["items"] == [] and past_end["total"] == 9
    assert client.get("/companies", params={"page_size": 500}).status_code == 422


def test_name_search_prefix_first(client):
    assert names(client.get("/companies", params={"q": "ACME"})) == [
        "Acme Ltd", "Acme Widgets B.V.", "Bigacme Holdings"]
    assert names(client.get("/companies", params={"q": "ac"})) == [  # short: LIKE fallback
        "Acme Ltd", "Acme Widgets B.V.", "Bigacme Holdings"]
    assert names(client.get("/companies", params={"q": "  globex   corp "})) == ["Globex Corporation"]


@pytest.mark.parametrize(("q", "found_by"), [
    ("soft", "register name"),             # "Microsoft Limited" -> Microsoft
    ("alphabet", "seed alias"),            # -> Google
    ("google netherlands", "NL register name"),
    ("public sector", "USCIS filing name"),  # "GOOGLE PUBLIC SECTOR LLC"
])
def test_name_search_reaches_every_name_a_company_has(client, q, found_by):
    expected = "Microsoft" if q == "soft" else "Google"
    assert names(client.get("/companies", params={"q": q})) == [expected], found_by


@pytest.mark.parametrize("q", ['"Quoted"', "o'brien", "& sons", 'quoted" OR "acme', "%", "_"])
def test_special_characters_are_literal(client, q):
    expected = [] if q in ("%", "_", 'quoted" OR "acme') else [OBRIEN]
    assert names(client.get("/companies", params={"q": q})) == expected


def test_country_filter_repeats_mean_all_of_them(client):
    assert names(client.get("/companies", params={"country": "US"})) == ["Apple", "Google"]
    assert names(client.get("/companies", params={"country": ["gb", "US"]})) == ["Google"]
    assert names(client.get("/companies", params={"country": "NL"})) == ["Google", "Acme Widgets B.V."]
    assert client.get("/companies", params={"country": "GB"}).json()["total"] == 7
    assert client.get("/companies", params={"country": "DK"}).json()["total"] == 0
    assert client.get("/companies", params={"country": "GBR"}).status_code == 422


def test_tech_and_list_filters(client):
    assert names(client.get("/companies", params={"is_tech": "true"})) == ["Apple", "Google", "Microsoft"]
    assert names(client.get("/companies", params={"is_tech": "false"})) == ACTIVE[3:]
    assert names(client.get("/companies", params={"list": "sp500"})) == ["Apple", "Google", "Microsoft"]
    assert names(client.get("/companies", params={"list": "tech", "country": "GB"})) == [
        "Google", "Microsoft"]
    assert client.get("/companies", params={"list": "fortune500"}).status_code == 422


def test_notable_scope_keeps_well_known_companies(client):
    assert names(client.get("/companies", params={"scope": "notable"})) == ["Apple", "Google", "Microsoft"]
    assert names(client.get("/companies", params={"scope": "notable", "q": "acme"})) == []
    assert client.get("/companies", params={"scope": "all"}).json()["total"] == 9  # the default
    assert client.get("/companies", params={"scope": "famous"}).status_code == 422


def test_min_us_approvals_uses_new_employment_in_one_fiscal_year(client):
    assert names(client.get("/companies", params={"min_us_approvals": 1000})) == ["Google"]
    body = client.get("/companies", params={"min_us_approvals": 1000, "us_year": 2023}).json()
    assert [i["name"] for i in body["items"]] == ["Apple", "Google"]
    assert body["us_year"] == 2023 and body["items"][0]["us"]["approvals_new"] == 1500
    assert names(client.get("/companies", params={"min_us_approvals": 1, "us_year": 2019})) == []
    assert client.get("/companies", params={"us_year": 2019}).json()["items"][0]["us"] is None
    assert client.get("/companies", params={"min_us_approvals": -1}).status_code == 422


def test_sorting(client):
    assert names(client.get("/companies", params={"sort": "us_approvals"}))[:4] == [
        "Google", "Apple", "Microsoft", "Acme Ltd"]  # zero approvals beat no US data
    assert names(client.get("/companies", params={"sort": "name"})) == [
        "Acme Ltd", "Acme Widgets B.V.", "Apple", "Bigacme Holdings", "Globex Corporation",
        "Google", "Hooli Ltd", "Microsoft", OBRIEN]
    assert client.get("/companies", params={"sort": "size"}).status_code == 422


def test_location_and_route_filters_go_through_register_records(client):
    assert names(client.get("/companies", params={"location": "manchester"})) == ["Bigacme Holdings"]
    assert names(client.get("/companies", params={"location": "berk"})) == ["Microsoft"]
    assert names(client.get("/companies", params={"location": "bristol", "q": "globex"})) == [
        "Globex Corporation"]
    assert names(client.get("/companies", params={"visa_route": GBM})) == ["Google", "Globex Corporation"]
    assert names(client.get("/companies", params={"visa_route": "Creative Worker"})) == ["Acme Ltd"]
    assert names(client.get("/companies", params={"visa_route": "Creative Worker", "status": "all"})) == [
        "Acme Ltd", "Initech Ltd"]
    assert names(client.get("/companies", params={"location": "leeds", "status": "inactive"})) == [
        "Initech Ltd"]


def test_status_filter(client):
    with client.session_factory() as s:
        everyone = s.scalar(select(func.count()).select_from(CanonicalCompany))
    inactive = client.get("/companies", params={"status": "inactive", "q": "initech"}).json()
    [initech] = inactive["items"]
    assert (initech["status"], initech["countries"], initech["routes"]) == ("inactive", [], [])
    assert client.get("/companies", params={"status": "all"}).json()["total"] == everyone
    assert client.get("/companies", params={"status": "inactive"}).json()["total"] == everyone - 9
    assert client.get("/companies", params={"status": "removed"}).status_code == 422


def test_search_index_follows_updates(client):
    moved = [r if r.name != "Bigacme Holdings" else rec("Bigacme Holdings", city="Manchester",
                                                          region="Lancashire") for r in DAY1]
    ingest(ListSource(moved), session_factory=client.session_factory, now=day(2))
    assert names(client.get("/companies", params={"location": "greater"})) == []
    assert names(client.get("/companies", params={"location": "lancashire"})) == ["Bigacme Holdings"]
    assert names(client.get("/companies", params={"q": "bigacme"})) == ["Bigacme Holdings"]  # no dupes


def test_sponsor_countries_follow_remapping(client):
    gone = [r for r in DAY1 if r.name != "Globex Corporation"]
    ingest(ListSource(gone), session_factory=client.session_factory, now=day(2))
    assert "Globex Corporation" in names(client.get("/companies"))  # not re-mapped yet
    with client.session_factory() as s:
        map_registers(s)
        s.commit()
    assert "Globex Corporation" not in names(client.get("/companies", params={"country": "GB"}))
    globex = client.get(f"/companies/{company(client, 'Globex Corporation')}").json()
    assert globex["status"] == "inactive" and globex["countries"][0]["can_sponsor"] is False


# -- GET /companies/{id} -------------------------------------------------------------------------


def test_company_detail_merges_every_source(client):
    with client.session_factory() as s:
        google_id = seed_id(s, "Google")
    d = client.get(f"/companies/{google_id}").json()
    assert (d["id"], d["name"], d["status"], d["ticker"], d["hq_country"]) == (
        google_id, "Google", "active", "GOOGL", "US")
    assert d["lists"] == ["sp500", "tech"] and d["is_tech"] is True
    assert d["aliases"] == ["Alphabet", "DeepMind", "DeepMind Technologies", "Google Cloud"]
    assert d["website"] == "https://about.google" and "careers" in d["careers_url"]  # links.csv

    gb, nl, us = d["countries"]
    assert (gb["country"], gb["source"], gb["can_sponsor"]) == ("GB", "test", True)
    assert gb["routes"] == [GBM, "Skilled Worker"] and gb["ratings"] == ["A"]
    assert (gb["locations"], gb["records"], gb["active_records"]) == (["London"], 1, 1)
    assert gb["source_url"] == "https://example.org/register"
    assert (nl["country"], nl["routes"], nl["registration_ids"]) == ("NL", [NL_WORK], ["34198589"])
    assert (us["country"], us["source"], us["routes"], us["records"]) == ("US", "us_uscis", ["H-1B"], None)

    assert d["us"]["latest"] == {"year": 2024, "approvals_new": 1056, "approvals_total": 5374,
                                 "denials_total": 65}
    assert [y["year"] for y in d["us"]["years"]] == [2023, 2024]
    assert d["us"]["petitioners"] == [{"name": "GOOGLE LLC", "state": "CA", "city": None},
                                      {"name": "GOOGLE PUBLIC SECTOR LLC", "state": "VA", "city": None}]
    assert d["us"]["source_url"] == uscis.HUB_URL

    assert d["records_total"] == 2
    uk_rec, nl_rec = d["records"]
    assert (uk_rec["source"], uk_rec["name"], uk_rec["city"], uk_rec["status"]) == (
        "test", "Google (UK) Limited", "London", "active")
    assert [lic["visa_route"] for lic in uk_rec["licences"]] == [GBM, "Skilled Worker"]
    assert (nl_rec["country"], nl_rec["registration_id"]) == ("NL", "34198589")


def test_company_detail_without_us_approvals_or_current_sponsorship(client):
    with client.session_factory() as s:
        microsoft_id = seed_id(s, "Microsoft")
    ms = client.get(f"/companies/{microsoft_id}").json()
    assert [(p["country"], p["can_sponsor"]) for p in ms["countries"]] == [("GB", True), ("US", False)]
    assert ms["us"]["latest"]["approvals_total"] == 0

    initech = client.get(f"/companies/{company(client, 'Initech Ltd')}").json()
    assert initech["status"] == "inactive" and initech["us"] is None and initech["lists"] == []
    [gb] = initech["countries"]
    assert (gb["can_sponsor"], gb["routes"], gb["active_records"]) == (False, ["Creative Worker"], 0)
    [record] = initech["records"]
    assert record["status"] == "removed" and record["removed_at"].startswith("2026-11-02")
    assert [(lic["visa_route"], lic["status"]) for lic in record["licences"]] == [
        ("Creative Worker", "removed")]


def test_company_detail_unknown_id(client):
    resp = client.get("/companies/999999")
    assert resp.status_code == 404 and "999999" in resp.json()["detail"]
    assert client.get("/companies/abc").status_code == 422


# -- GET /companies/{id}/trend -------------------------------------------------------------------


def test_trend(client):
    with client.session_factory() as s:
        google_id = seed_id(s, "Google")
    t = client.get(f"/companies/{google_id}/trend").json()
    assert (t["company_id"], t["name"], t["source"]) == (google_id, "Google", "us_uscis")
    assert [(y["year"], y["approvals_new"], y["approvals_total"], y["denials_total"])
            for y in t["years"]] == [(2023, 1263, 5465, 60), (2024, 1056, 5374, 65)]
    assert t["by_petitioner"] is None

    split = client.get(f"/companies/{google_id}/trend", params={"by": "petitioner"}).json()
    assert [(p["name"], [y["approvals_new"] for y in p["years"]]) for p in split["by_petitioner"]] == [
        ("GOOGLE LLC", [1263, 1051]), ("GOOGLE PUBLIC SECTOR LLC", [0, 5])]


def test_trend_without_us_data_and_errors(client):
    hooli = company(client, "Hooli Ltd")
    assert client.get(f"/companies/{hooli}/trend").json()["years"] == []
    assert client.get(f"/companies/{hooli}/trend", params={"by": "petitioner"}).json()[
        "by_petitioner"] == []
    assert client.get("/companies/999999/trend").status_code == 404
    assert client.get(f"/companies/{hooli}/trend", params={"by": "state"}).status_code == 422


# -- /stats --------------------------------------------------------------------------------------


def test_stats(client):
    body = client.get("/stats").json()
    assert body["companies"] == {"active": 10, "removed": 1, "total": 11}
    assert body["licences"] == {"active": 13, "removed": 1, "total": 14}
    assert body["by_country"] == [{"country": "GB", "active": 8, "removed": 1, "total": 9},
                                  {"country": "NL", "active": 2, "removed": 0, "total": 2}]
    routes = {r["visa_route"]: r["companies"] for r in body["by_visa_route"]}
    assert routes == {"Skilled Worker": 7, GBM: 2, "Creative Worker": 1, "Scale-up": 1, NL_WORK: 2}
    assert body["by_visa_route"][0]["visa_route"] == "Skilled Worker"  # most common first


# -- /changes ------------------------------------------------------------------------------------


def test_changes_since_date(client):
    body = client.get("/changes", params={"since": "2026-11-02"}).json()
    assert body["counts"] == {"added": 1, "removed": 1}
    assert [(c["kind"], c["company"]["name"]) for c in body["added"]] == [("added", "Hooli Ltd")]
    assert [(c["kind"], c["company"]["name"], c["company"]["status"]) for c in body["removed"]] == [
        ("removed", "Initech Ltd", "removed")]
    assert body["since"].startswith("2026-11-02T00:00:00")


def test_changes_link_to_the_canonical_company(client):
    body = client.get("/changes", params={"since": "2026-11-02"}).json()
    assert body["added"][0]["company"]["canonical_id"] == company(client, "Hooli Ltd")
    assert body["removed"][0]["company"]["canonical_id"] == company(client, "Initech Ltd")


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
        body = c.get("/changes", params={"since": "2026-01-01"}).json()
        assert body["counts"] == {"added": 0, "removed": 0}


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


def test_sources_report_freshness_from_the_last_successful_run(client):
    def uk():
        return next(x for x in client.get("/sources").json() if x["source"] == "uk")

    assert (uk()["country"], uk()["published_at"], uk()["checked_at"]) == ("GB", None, None)
    with client.session_factory() as s:
        s.add_all([
            IngestionRun(source="uk", started_at=day(5), finished_at=day(5), status=RunStatus.success,
                         rows_fetched=100, added=3, removed=1, source_published_at=day(4)),
            IngestionRun(source="uk", started_at=day(6), finished_at=day(6), status=RunStatus.failed,
                         rows_fetched=0, added=0, removed=0, error="boom"),
        ])
        s.commit()
    body = uk()
    assert body["published_at"].startswith("2026-11-05") and body["checked_at"].startswith("2026-11-06")
    assert "error" not in body and "last_run" not in body  # public: no run details
