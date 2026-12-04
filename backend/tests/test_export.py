"""GET /companies.csv: the /companies results as a spreadsheet-safe CSV download."""

import csv
import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.api import companies as companies_api
from app.api.companies import CSV_COLUMNS, _cell
from app.config import Settings
from app.entities.seeds import load_seeds
from app.main import create_app
from app.models import CanonicalCompany


@pytest.fixture
def client(session_factory):
    with session_factory() as s:
        load_seeds(s)
        s.execute(update(CanonicalCompany)
                  .where(CanonicalCompany.canonical_name.in_(["Stripe", "Google", "Pfizer", "Visa Inc."]))
                  .values(sponsor_countries="GB"))
        s.commit()
    with TestClient(create_app(Settings(scheduler_enabled=False), session_factory)) as c:
        yield c


def rows(resp) -> list[dict]:
    assert resp.status_code == 200, resp.text
    assert resp.text.startswith("﻿")  # BOM for Excel
    return list(csv.DictReader(io.StringIO(resp.text.lstrip("﻿"))))


def test_export_matches_list_filters_and_order(client):
    q = {"scope": "notable", "segment": "tech", "sort": "name"}
    listed = [i["name"] for i in client.get("/companies", params=q).json()["items"]]
    resp = client.get("/companies.csv", params=q)
    got = rows(resp)
    assert [r["name"] for r in got] == listed == ["Google", "Stripe", "Visa Inc."]
    assert list(got[0]) == CSV_COLUMNS
    assert resp.headers["content-type"].startswith("text/csv")
    assert "attachment" in resp.headers["content-disposition"]
    assert (resp.headers["x-total-count"], resp.headers["x-truncated"]) == ("3", "false")
    stripe = next(r for r in got if r["name"] == "Stripe")
    assert (stripe["sponsors_in"], stripe["tech_segment"], stripe["lists"]) == ("GB", "fintech", "tech")
    assert stripe["careers_url"].startswith("https://") and stripe["website"].startswith("https://")


def test_export_is_capped(client, monkeypatch):
    monkeypatch.setattr(companies_api, "MAX_EXPORT", 2)
    resp = client.get("/companies.csv", params={"scope": "notable"})
    assert len(rows(resp)) == 2
    assert (resp.headers["x-total-count"], resp.headers["x-truncated"]) == ("4", "true")


def test_cells_that_spreadsheets_would_run_are_quoted():
    assert _cell("=HYPERLINK(\"x\")") == "'=HYPERLINK(\"x\")"
    assert _cell("+44 Ltd") == "'+44 Ltd" and _cell("@home") == "'@home"
    assert _cell("Acme") == "Acme" and _cell(None) == "" and _cell(12) == "12"


def test_list_openapi_keeps_its_filters(client):
    params = {p["name"] for p in client.get("/openapi.json").json()["paths"]["/companies"]["get"]["parameters"]}
    assert {"q", "country", "segment", "sector", "list", "sort", "page", "page_size"} <= params
