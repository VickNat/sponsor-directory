"""Discovery + streaming download, against a mocked GOV.UK (no network)."""

from datetime import datetime, timezone

import httpx
import pytest

from app.sources import SourceError
from app.sources.uk import CONTENT_API_URL, HOMEPAGE_URL, UKSponsorRegister

CSV_URL = "https://assets.publishing.service.gov.uk/media/abc/SP_-_Worker_Register_-_2026-11-27.csv"


def _content_api_json(url: str = CSV_URL) -> dict:
    return {
        "public_updated_at": "2026-11-27T10:34:57+00:00",
        "details": {
            "attachments": [
                {"title": "Guidance (PDF)", "url": "https://assets.publishing.service.gov.uk/g.pdf",
                 "content_type": "application/pdf"},
                {"title": "Register of Worker and Temporary Worker licensed sponsors", "url": url,
                 "content_type": "text/csv"},
            ]
        },
    }


def _chunks(data: bytes, size: int = 7):
    # Small odd-sized chunks split the BOM, CRLFs and multi-byte UTF-8 across chunk boundaries.
    for i in range(0, len(data), size):
        yield data[i : i + size]


def _source(routes: dict) -> UKSponsorRegister:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url not in routes:
            return httpx.Response(404)
        return routes[url]() if callable(routes[url]) else routes[url]

    return UKSponsorRegister(client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_fetch_via_content_api_streams_all_records(uk_sample_bytes):
    src = _source({
        CONTENT_API_URL: httpx.Response(200, json=_content_api_json()),
        CSV_URL: lambda: httpx.Response(200, content=_chunks(uk_sample_bytes)),
    })
    records = list(src.fetch())

    assert len(records) == 12
    assert "Café Zoë Ltd" in {r.name for r in records}
    assert src.snapshot.file_url == CSV_URL
    assert src.snapshot.published_at == datetime(2026, 11, 27, 10, 34, 57, tzinfo=timezone.utc)
    assert src.stats.rows_read == 15


def test_falls_back_to_page_scrape_when_content_api_fails(uk_sample_bytes):
    page = f'<html><a href="/guidance">x</a><a class="gem-c-attachment" href="{CSV_URL}">CSV</a></html>'
    src = _source({
        CONTENT_API_URL: httpx.Response(503),
        HOMEPAGE_URL: httpx.Response(200, text=page),
        CSV_URL: lambda: httpx.Response(200, content=_chunks(uk_sample_bytes)),
    })
    assert len(list(src.fetch())) == 12
    assert src.snapshot.file_url == CSV_URL
    assert src.snapshot.published_at is None


def test_rejects_csv_links_outside_govuk():
    src = _source({
        CONTENT_API_URL: httpx.Response(200, json=_content_api_json("https://evil.example/x.csv")),
        HOMEPAGE_URL: httpx.Response(200, text='<a href="https://evil.example/x.csv">CSV</a>'),
    })
    with pytest.raises(SourceError, match="no CSV link"):
        list(src.fetch())


def test_no_csv_anywhere_raises():
    src = _source({
        CONTENT_API_URL: httpx.Response(200, json={"details": {"attachments": []}}),
        HOMEPAGE_URL: httpx.Response(200, text="<html>nothing here</html>"),
    })
    with pytest.raises(SourceError, match="no CSV link"):
        list(src.fetch())


def test_download_error_raises_source_error():
    src = _source({
        CONTENT_API_URL: httpx.Response(200, json=_content_api_json()),
        CSV_URL: httpx.Response(404),
    })
    with pytest.raises(SourceError, match="download failed"):
        list(src.fetch())


def test_csv_url_serving_html_raises():
    src = _source({
        CONTENT_API_URL: httpx.Response(200, json=_content_api_json()),
        CSV_URL: httpx.Response(200, text="<!DOCTYPE html><title>Maintenance</title>"),
    })
    with pytest.raises(SourceError, match="header missing"):
        list(src.fetch())


def test_broken_download_fails_before_any_record_is_yielded(uk_sample_bytes):
    def flaky():
        yield uk_sample_bytes[:200]  # enough for the header and a few complete rows
        raise httpx.ReadError("connection reset")

    src = _source({
        CONTENT_API_URL: httpx.Response(200, json=_content_api_json()),
        CSV_URL: lambda: httpx.Response(200, content=flaky()),
    })
    records = src.fetch()
    with pytest.raises(SourceError, match="download failed"):
        next(records)  # the whole file is downloaded before parsing starts


def test_oversized_download_is_rejected(uk_sample_bytes, monkeypatch):
    monkeypatch.setattr("app.sources.uk.MAX_DOWNLOAD_BYTES", 100)
    src = _source({
        CONTENT_API_URL: httpx.Response(200, json=_content_api_json()),
        CSV_URL: lambda: httpx.Response(200, content=_chunks(uk_sample_bytes, 64)),
    })
    with pytest.raises(SourceError, match="exceeds"):
        list(src.fetch())
