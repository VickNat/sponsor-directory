"""Shared helpers for sources published as HTML tables (stdlib only)."""

import re
from datetime import datetime, timezone
from html.parser import HTMLParser

import httpx

from app.config import get_settings
from app.sources.base import SourceError


class _TableParser(HTMLParser):
    """Collects the text of every <tr> row (both <th> and <td> cells) in document order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._row is not None and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def table_rows(html: str, required_header: tuple[str, ...]) -> list[list[str]]:
    """Data rows of the table whose header row contains all of `required_header` (casefolded
    substrings, in column order). Raises SourceError if no such header is found."""
    parser = _TableParser()
    parser.feed(html)
    for i, row in enumerate(parser.rows):
        cells = [c.casefold() for c in row]
        if len(cells) >= len(required_header) and all(
            want in cell for want, cell in zip(required_header, cells, strict=False)
        ):
            return [r for r in parser.rows[i + 1 :] if any(c.strip() for c in r)]
    raise SourceError(f"no table with header {required_header} found")


MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"], start=1)}


def parse_updated_date(html: str) -> datetime | None:
    """Find a "last updated" date: "last updated on 3 November 2026" or "Last updated 21-10-2026"."""
    text = " ".join(re.sub(r"<[^>]+>", " ", html).split())
    m = re.search(r"(?i)last updated(?: on)?\s+(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", text)
    if m and m.group(2).casefold() in MONTHS:
        return datetime(int(m.group(3)), MONTHS[m.group(2).casefold()], int(m.group(1)), tzinfo=timezone.utc)
    m = re.search(r"(?i)last updated(?: on)?\s+(\d{1,2})-(\d{1,2})-(\d{4})", text)
    if m:
        return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)), tzinfo=timezone.utc)
    return None


def default_client() -> httpx.Client:
    settings = get_settings()
    return httpx.Client(
        headers={"User-Agent": settings.http_user_agent},
        timeout=httpx.Timeout(settings.http_timeout_seconds, connect=15.0),
        follow_redirects=True,  # IND has renamed its register URLs before (301s)
        transport=httpx.HTTPTransport(retries=2),
    )


def get_html(client: httpx.Client, url: str) -> str:
    try:
        resp = client.get(url)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise SourceError(f"could not fetch {url}: {exc}") from exc
    return resp.text
