"""UK Home Office register of licensed sponsors (Worker and Temporary Worker routes).

The CSV is republished most working days under a new URL, so the link is discovered on every run:
first from the GOV.UK Content API (structured JSON listing the publication's attachments), then by
scraping the publication page as a fallback. The file (~11 MB, ~140k rows) is streamed and parsed
row by row.

CSV columns: Organisation Name, Town/City, County, Type & Rating, Route. There is one row per
(organisation, town, route); "Type & Rating" packs the tier and the rating together, e.g.
"Worker (A rating)" or "Temporary Worker (A (Premium))".
"""

import csv
import io
import logging
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urljoin, urlparse

import httpx

from app.config import get_settings
from app.normalize import clean, key
from app.sources.base import RegisterSource, Snapshot, SourceError, SponsorRecord

log = logging.getLogger(__name__)

PAGE_PATH = "/government/publications/register-of-licensed-sponsors-workers"
HOMEPAGE_URL = f"https://www.gov.uk{PAGE_PATH}"
CONTENT_API_URL = f"https://www.gov.uk/api/content{PAGE_PATH}"

# Only follow CSV links that point at GOV.UK's own hosts.
ALLOWED_FILE_HOSTS = frozenset({"assets.publishing.service.gov.uk", "www.gov.uk"})

# Header (as normalised by app.normalize.key) for each field we read.
COLUMNS = {
    "name": "organisation name",
    "city": "town/city",
    "region": "county",
    "type_rating": "type & rating",
    "route": "route",
}

_CSV_HREF = re.compile(r"""href=["']([^"']+?\.csv)(?:\?[^"']*)?["']""", re.IGNORECASE)
_TYPE_RATING = re.compile(r"^(?P<tier>[^()]+?)\s*\((?P<inner>.*)\)$")


@dataclass
class ParseStats:
    rows_read: int = 0
    records_yielded: int = 0
    skipped: Counter = field(default_factory=Counter)
    rows_with_decode_errors: int = 0


def parse_type_rating(raw: str | None) -> tuple[str | None, str | None]:
    """Split "Worker (A rating)" into ("Worker", "A").

    >>> parse_type_rating("Temporary Worker (A (Premium))")
    ('Temporary Worker', 'A (Premium)')
    >>> parse_type_rating("Worker (UK Expansion Worker: Provisional )")
    ('Worker', 'Provisional')
    """
    raw = clean(raw)
    if not raw:
        return None, None
    m = _TYPE_RATING.match(raw)
    if not m:
        return raw, None
    tier = clean(m["tier"])
    inner = clean(m["inner"])
    if not inner:
        return tier, None
    folded = inner.casefold()
    if folded.endswith(" rating"):
        return tier, inner[: -len(" rating")].strip()
    if "provisional" in folded:
        return tier, "Provisional"
    return tier, inner  # e.g. "A (Premium)", "A (SME+)"


def parse_register(
    lines: Iterable[str],
    *,
    source_url: str = HOMEPAGE_URL,
    country: str = "GB",
    stats: ParseStats | None = None,
) -> Iterator[SponsorRecord]:
    """Parse the register CSV from any iterable of text lines (file object, stream, list).

    Raises SourceError if the header doesn't contain the expected columns.
    """
    stats = stats if stats is not None else ParseStats()
    reader = csv.reader(lines)

    header = next(reader, None)
    if header is None:
        raise SourceError("register CSV is empty")
    positions = {key(h): i for i, h in enumerate(header)}
    missing = [col for col in COLUMNS.values() if col not in positions]
    if missing:
        raise SourceError(f"register CSV header missing columns {missing}; got {header!r}")
    idx = {fld: positions[col] for fld, col in COLUMNS.items()}
    width = max(idx.values()) + 1

    for row in reader:
        if not any(cell.strip() for cell in row):
            continue  # blank line
        stats.rows_read += 1
        if len(row) < width:
            row = row + [""] * (width - len(row))
        if any("�" in cell for cell in row):
            stats.rows_with_decode_errors += 1

        name = clean(row[idx["name"]])
        if not name:
            stats.skipped["missing organisation name"] += 1
            continue
        route = clean(row[idx["route"]])
        if not route:
            stats.skipped["missing route"] += 1
            continue
        tier, rating = parse_type_rating(row[idx["type_rating"]])

        stats.records_yielded += 1
        yield SponsorRecord(
            name=name,
            country=country,
            city=clean(row[idx["city"]]),
            region=clean(row[idx["region"]]),
            visa_route=route,
            tier=tier,
            rating=rating,
            source_url=source_url,
        )


class _ByteIterReader(io.RawIOBase):
    """Adapts an iterator of byte chunks to a readable file object, so that io.TextIOWrapper and
    csv can stream it. csv needs real line endings to handle quoted fields that span lines, which
    is why we don't split into lines ourselves."""

    def __init__(self, chunks: Iterator[bytes]):
        self._chunks = chunks
        self._buf = b""

    def readable(self) -> bool:
        return True

    def readinto(self, b) -> int:
        while not self._buf:
            try:
                self._buf = next(self._chunks)
            except StopIteration:
                return 0
        n = min(len(b), len(self._buf))
        b[:n] = self._buf[:n]
        self._buf = self._buf[n:]
        return n


def _check_file_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_FILE_HOSTS:
        raise SourceError(f"refusing CSV link outside GOV.UK: {url}")
    return url


class UKSponsorRegister(RegisterSource):
    key = "uk"
    country = "GB"
    display_name = "UK register of licensed sponsors: workers"
    homepage_url = HOMEPAGE_URL

    def __init__(self, client: httpx.Client | None = None):
        super().__init__()
        self.stats = ParseStats()
        self._owns_client = client is None
        if client is None:
            settings = get_settings()
            client = httpx.Client(
                headers={"User-Agent": settings.http_user_agent},
                timeout=httpx.Timeout(settings.http_timeout_seconds, connect=15.0),
                follow_redirects=True,
                transport=httpx.HTTPTransport(retries=2),  # retries connection failures only
            )
        self._client = client

    # -- discovery ---------------------------------------------------------------------------

    def resolve(self) -> Snapshot:
        """Find the current CSV. Content API first, publication-page scrape as fallback."""
        try:
            return self._resolve_via_content_api()
        except (httpx.HTTPError, ValueError, SourceError) as exc:
            log.warning("GOV.UK Content API lookup failed (%s); falling back to page scrape", exc)
        return self._resolve_via_page()

    def _resolve_via_content_api(self) -> Snapshot:
        resp = self._client.get(CONTENT_API_URL)
        resp.raise_for_status()
        data = resp.json()
        attachments = (data.get("details") or {}).get("attachments") or []
        csvs = [
            a
            for a in attachments
            if str(a.get("content_type", "")).startswith("text/csv")
            or str(a.get("url", "")).lower().endswith(".csv")
        ]
        if not csvs:
            raise SourceError("Content API listed no CSV attachment")
        # Prefer the workers register if the publication ever carries more than one CSV.
        csvs.sort(key=lambda a: "worker" not in str(a.get("title", "")).casefold())
        url = _check_file_url(urljoin("https://www.gov.uk/", csvs[0]["url"]))
        published = data.get("public_updated_at")
        return Snapshot(
            file_url=url, published_at=datetime.fromisoformat(published) if published else None
        )

    def _resolve_via_page(self) -> Snapshot:
        try:
            resp = self._client.get(HOMEPAGE_URL)
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise SourceError(f"could not load {HOMEPAGE_URL}: {exc}") from exc
        for href in _CSV_HREF.findall(resp.text):
            url = urljoin(HOMEPAGE_URL, href)
            try:
                return Snapshot(file_url=_check_file_url(url))
            except SourceError:
                continue
        raise SourceError(f"no CSV link found on {HOMEPAGE_URL}")

    # -- fetch -------------------------------------------------------------------------------

    def fetch(self) -> Iterator[SponsorRecord]:
        self.stats = ParseStats()
        self.snapshot = self.resolve()
        url = self.snapshot.file_url
        assert url is not None
        log.info("downloading %s", url)
        try:
            with self._client.stream("GET", url) as resp:
                resp.raise_for_status()
                text = io.TextIOWrapper(
                    io.BufferedReader(_ByteIterReader(resp.iter_bytes()), buffer_size=64 * 1024),
                    encoding="utf-8-sig",  # the file starts with a BOM
                    errors="replace",  # counted in stats.rows_with_decode_errors
                    newline="",  # let csv see the raw CRLFs
                )
                yield from parse_register(
                    text, source_url=self.homepage_url, country=self.country, stats=self.stats
                )
        except httpx.HTTPError as exc:
            raise SourceError(f"download failed for {url}: {exc}") from exc
        if self.stats.rows_with_decode_errors:
            log.warning("%d rows had undecodable bytes", self.stats.rows_with_decode_errors)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
