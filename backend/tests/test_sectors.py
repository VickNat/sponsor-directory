"""Tech segments from the seed lists, and the segment/sector filters and /sectors counts."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.config import Settings
from app.entities.seeds import SEGMENTS, _segment, load_seeds, merge_seeds, read_sp500, read_tech
from app.main import create_app
from app.models import CanonicalCompany


def test_segments_from_gics_and_curated_overrides():
    merged, _ = merge_seeds(read_sp500() + read_tech())
    by = {m.name: m for m in merged}
    assert by["Amazon"].segment == "software"  # GICS says Broadline Retail; curated wins
    assert by["Apple"].segment == "hardware"
    assert by["IBM"].segment == "it_services"
    assert (by["Visa Inc."].segment, by["Visa Inc."].is_tech) == ("fintech", True)  # payments
    assert by["JetBrains"].sector == "Information Technology"  # curated, not in the S&P
    assert by["Stripe"].sector == "Financials"
    assert all(m.segment in SEGMENTS for m in merged if m.is_tech)
    assert by["Pfizer"].segment is None and not by["Pfizer"].is_tech


def test_unknown_segment_is_rejected():
    with pytest.raises(ValueError, match="unknown segment"):
        _segment("crypto", "Somebody")


@pytest.fixture
def client(session_factory):
    with session_factory() as s:
        load_seeds(s)
        # Pretend a few companies sponsor somewhere now (normally set by signal rebuilds).
        s.execute(update(CanonicalCompany)
                  .where(CanonicalCompany.canonical_name.in_(["Stripe", "Google", "Pfizer", "Visa Inc."]))
                  .values(sponsor_countries="GB"))
        s.commit()
    with TestClient(create_app(Settings(scheduler_enabled=False), session_factory)) as c:
        yield c


def names(resp) -> set[str]:
    assert resp.status_code == 200, resp.text
    return {i["name"] for i in resp.json()["items"]}


def test_segment_and_sector_filters(client):
    q = {"scope": "notable"}
    assert names(client.get("/companies", params={**q, "segment": "fintech"})) == {"Stripe", "Visa Inc."}
    assert names(client.get("/companies", params={**q, "segment": "tech"})) == {"Stripe", "Visa Inc.", "Google"}
    assert names(client.get("/companies", params={**q, "sector": "Health Care"})) == {"Pfizer"}
    item = client.get("/companies", params={**q, "segment": "software"}).json()["items"][0]
    assert (item["name"], item["segment"], item["sector"]) == ("Google", "software", "Communication Services")
    assert client.get("/companies", params={"segment": "crypto"}).status_code == 422


def test_sectors_counts(client):
    body = client.get("/sectors").json()
    assert body["tech"] == 3
    assert [s["key"] for s in body["segments"]] == list(SEGMENTS)
    assert {s["key"]: s["count"] for s in body["segments"]} == {"software": 1, "hardware": 0,
                                                                 "it_services": 0, "fintech": 2}
    assert {"key": "Health Care", "count": 1} in body["sectors"]


def test_company_detail_has_segment(client, session_factory):
    with session_factory() as s:
        cid = s.scalar(select(CanonicalCompany.id).where(CanonicalCompany.canonical_name == "Stripe"))
    assert client.get(f"/companies/{cid}").json()["segment"] == "fintech"
