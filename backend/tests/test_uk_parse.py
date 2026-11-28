import io

import pytest

from app.sources import SourceError
from app.sources.uk import HOMEPAGE_URL, ParseStats, parse_register, parse_type_rating


def _parse(data: bytes, stats: ParseStats | None = None):
    text = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8-sig", newline="")
    return list(parse_register(text, stats=stats))


def test_sample_counts(uk_sample_bytes):
    stats = ParseStats()
    records = _parse(uk_sample_bytes, stats)
    assert stats.rows_read == 15  # blank line not counted
    assert stats.skipped == {"missing route": 2, "missing organisation name": 1}
    assert stats.records_yielded == len(records) == 12
    assert stats.rows_with_decode_errors == 0


def test_cleans_whitespace_and_parses_rating(uk_sample_bytes):
    by_name = {}
    for r in _parse(uk_sample_bytes):
        by_name.setdefault(r.name, []).append(r)

    first = by_name["AaruvikA Limited"][0]
    assert (first.city, first.region, first.country) == ("Edinburgh", None, "GB")
    assert (first.tier, first.rating, first.visa_route) == ("Worker", "A", "Skilled Worker")
    assert first.source_url == HOMEPAGE_URL

    assert by_name["Asian African Foods Ltd"][0].city == "London"

    smith = by_name["Smith, Jones & Co LLP"][0]  # quoted comma
    assert (smith.region, smith.rating) == ("Greater Manchester", "B")

    assert "Multi Line Ltd" in by_name  # quoted embedded newline collapsed
    assert by_name["Café Zoë Ltd"][0].city == "Brighton"

    # Same organisation: two routes in London, plus a Bristol branch, plus an exact duplicate row.
    globex = {(r.city, r.visa_route) for r in by_name["Globex Corporation"]}
    assert globex == {
        ("London", "Skilled Worker"),
        ("London", "Global Business Mobility: Senior or Specialist Worker"),
        ("Bristol", "Skilled Worker"),
    }
    assert len(by_name["Globex Corporation"]) == 4  # duplicates are merged at ingest, not here


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Worker (A rating)", ("Worker", "A")),
        ("Worker (B rating)", ("Worker", "B")),
        ("Temporary Worker (A rating)", ("Temporary Worker", "A")),
        ("Worker (A (Premium))", ("Worker", "A (Premium)")),
        ("Temporary Worker (A (SME+))", ("Temporary Worker", "A (SME+)")),
        ("Worker (UK Expansion Worker: Provisional )", ("Worker", "Provisional")),
        ("  Worker   (A rating) ", ("Worker", "A")),
        ("Something New", ("Something New", None)),
        ("", (None, None)),
        (None, (None, None)),
    ],
)
def test_parse_type_rating(raw, expected):
    assert parse_type_rating(raw) == expected


def test_header_is_case_and_space_insensitive():
    data = b"ORGANISATION  NAME,town/city,County,Type & Rating,Route\r\nAcme,Leeds,,Worker (A rating),Skilled Worker\r\n"
    [rec] = _parse(data)
    assert rec.name == "Acme"


def test_missing_column_raises():
    data = b"Organisation Name,Town/City,County,Type & Rating\r\nAcme,Leeds,,Worker (A rating)\r\n"
    with pytest.raises(SourceError, match="route"):
        _parse(data)


def test_empty_file_raises():
    with pytest.raises(SourceError, match="empty"):
        _parse(b"")


def test_html_error_page_raises():
    with pytest.raises(SourceError, match="header missing"):
        _parse(b"<!DOCTYPE html><html><body>Service unavailable</body></html>")
