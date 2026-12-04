"""Company website and careers links: seed files, Wikidata parsing, the link checker, the API."""

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.config import Settings
from app.entities.links import _best, check_url, pad_cik, read_links, read_websites, wikidata_websites
from app.entities.normalize import company_key
from app.entities.seeds import load_seeds, merge_seeds, read_sp500, read_tech
from app.main import create_app
from app.models import CanonicalCompany


def test_pad_cik():
    assert pad_cik("320193") == "0000320193"
    assert pad_cik(" 0000320193 ") == "0000320193"
    assert pad_cik("") is None and pad_cik(None) is None and pad_cik("n/a") is None


def test_best_prefers_root_then_shortest():
    assert _best(["https://www.apple.com/uk/", "https://www.apple.com/"]) == "https://www.apple.com"
    assert _best(["https://ex.com/en/home", "https://ex.com/de"]) == "https://ex.com/de"


def test_seed_link_files_are_well_formed():
    links = read_links()
    assert links and all(r["website"] or r["careers_url"] for r in links)
    assert all(u.startswith("https://") for r in links for u in (r["website"], r["careers_url"]) if u)
    keys = [company_key(r["name"]) for r in links]
    assert len(keys) == len(set(keys)), "duplicate company in links.csv"
    # Every curated link names a seed company.
    seed_keys = {k for m in merge_seeds(read_sp500() + read_tech())[0] for k in m.keys()}
    assert set(keys) <= seed_keys
    sites = read_websites()
    assert all(len(cik) == 10 and cik.isdigit() for cik in sites)


def test_wikidata_websites_parses_bindings():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "landfall" in request.headers["user-agent"]
        assert b"0000320193" in request.content
        rows = [("0000320193", "https://www.apple.com/uk/"), ("0000320193", "https://www.apple.com/")]
        return httpx.Response(200, json={"results": {"bindings": [
            {"cik": {"value": c}, "site": {"value": s}} for c, s in rows]}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert wikidata_websites(["0000320193"], client) == {"0000320193": "https://www.apple.com"}


def test_check_url_verdicts():
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/slow":
            raise httpx.ReadTimeout("stalled", request=request)
        if path == "/down":
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response({"/ok": 200, "/bot": 403, "/picky": 406, "/gone": 404}[path], text="x")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        verdicts = {p: check_url(client, f"https://ex.com{p}").verdict
                    for p in ("/ok", "/bot", "/picky", "/gone", "/slow", "/down")}
    assert verdicts == {"/ok": "ok", "/bot": "blocked", "/picky": "blocked", "/gone": "broken",
                        "/slow": "blocked", "/down": "broken"}


def test_seed_applies_links(session_factory):
    with session_factory() as s:
        report = load_seeds(s)
        s.commit()
        assert report.unmatched_links == []
        by = {c.canonical_name: c for c in s.scalars(select(CanonicalCompany))}
    # Curated careers + website (not in the S&P).
    assert by["Stripe"].careers_url and by["Stripe"].website
    # S&P website from Wikidata's file, matched by CIK.
    apple = by["Apple Inc."] if "Apple Inc." in by else by["Apple"]
    assert apple.website and "apple.com" in apple.website


def test_careers_url_in_list_and_detail(session_factory):
    with session_factory() as s:
        load_seeds(s)
        s.execute(update(CanonicalCompany).where(CanonicalCompany.canonical_name == "Stripe")
                  .values(sponsor_countries="GB"))
        s.commit()
        cid = s.scalar(select(CanonicalCompany.id).where(CanonicalCompany.canonical_name == "Stripe"))
    with TestClient(create_app(Settings(scheduler_enabled=False), session_factory)) as c:
        item = c.get("/companies", params={"scope": "notable", "q": "Stripe"}).json()["items"][0]
        detail = c.get(f"/companies/{cid}").json()
    assert item["careers_url"] and item["careers_url"] == detail["careers_url"]
    assert detail["website"]
