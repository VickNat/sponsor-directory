"""Netherlands IND and Denmark SIRI sources, against mocked pages (no network)."""

from datetime import datetime, timezone

import httpx
import pytest

from app.sources import SourceError, get_source
from app.sources._html import parse_updated_date
from app.sources.dk import URL as DK_URL
from app.sources.dk import DKFastTrackCompanies
from app.sources.nl import REGISTERS, NLRecognisedSponsors
from tests.conftest import FIXTURES

NL_WORK, NL_RESEARCH = REGISTERS[0][0], REGISTERS[1][0]


def client(pages: dict[str, httpx.Response]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        return pages.get(str(request.url), httpx.Response(404))
    return httpx.Client(transport=httpx.MockTransport(handler))


def page(name: str) -> httpx.Response:
    return httpx.Response(200, text=(FIXTURES / name).read_text(encoding="utf-8"))


def test_sources_are_registered():
    assert get_source("nl").country == "NL"
    assert get_source("dk").country == "DK"


def test_nl_parses_both_registers():
    src = NLRecognisedSponsors(client({NL_WORK: page("nl_work_sample.html"),
                                       NL_RESEARCH: page("nl_research_sample.html")}))
    records = list(src.fetch())
    work = [r for r in records if r.visa_route == "Recognised sponsor: work"]
    research = [r for r in records if r.visa_route == "Recognised sponsor: research"]
    assert (len(work), len(research)) == (9, 2)
    by_name = {}
    for r in work:
        by_name.setdefault(r.name, []).append(r)
    assert by_name["Google Netherlands B.V."][0].registration_id == "34198589"
    assert by_name["Autoriteit Consument en Markt"][0].registration_id is None  # blank KvK
    assert {r.registration_id for r in by_name["Acme B.V."]} == {"00012345", "00067890"}  # leading zeros kept
    assert "Café Zoë B.V." in by_name  # HTML entities decoded
    assert all(r.city is None and r.country == "NL" and r.source_url == NL_WORK for r in work)
    assert src.snapshot.published_at == datetime(2026, 11, 3, tzinfo=timezone.utc)


def test_nl_fails_whole_run_if_one_register_fails():
    src = NLRecognisedSponsors(client({NL_WORK: page("nl_work_sample.html")}))  # research 404s
    with pytest.raises(SourceError, match="could not fetch"):
        list(src.fetch())


def test_nl_rejects_unexpected_page():
    src = NLRecognisedSponsors(client({NL_WORK: httpx.Response(200, text="<html>maintenance</html>"),
                                       NL_RESEARCH: page("nl_research_sample.html")}))
    with pytest.raises(SourceError, match="no table"):
        list(src.fetch())


def test_dk_parses_table_and_date():
    src = DKFastTrackCompanies(client({DK_URL: page("dk_sample.html")}))
    records = list(src.fetch())
    assert [r.name for r in records] == ["&TRADITION A/S", "Google Denmark ApS", "3Shape A/S"]
    assert records[1].registration_id == "33775873"
    assert {r.visa_route for r in records} == {"Fast-track certified"}
    assert src.snapshot.published_at == datetime(2026, 10, 21, tzinfo=timezone.utc)


def test_dk_empty_table_raises():
    html = '<table><tr><td>Name of company</td><td>CVR no.</td></tr></table>'
    src = DKFastTrackCompanies(client({DK_URL: httpx.Response(200, text=html)}))
    with pytest.raises(SourceError, match="empty"):
        list(src.fetch())


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("The overview was last updated on 3 November 2026.", datetime(2026, 11, 3, tzinfo=timezone.utc)),
        ("Last updated 21-10-2026 - Published by", datetime(2026, 10, 21, tzinfo=timezone.utc)),
        ("no date here", None),
    ],
)
def test_parse_updated_date(text, expected):
    assert parse_updated_date(text) == expected
