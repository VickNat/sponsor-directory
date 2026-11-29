"""Denmark: SIRI list of companies certified for the Fast-track scheme.

Certification gives faster processing. It is NOT required to hire: any Danish employer can use
the ordinary schemes. So this list is a subset of Danish sponsors, and it is labelled as
"Fast-track certified", never as "licensed". Certified companies have at least 20 full-time
staff, and certification is per CVR number.

The page is a single HTML table: Name of company | CVR no. (~1k rows), with "Last updated
DD-MM-YYYY" in the footer.
"""

from collections.abc import Iterator

import httpx

from app.normalize import clean
from app.sources._html import default_client, get_html, parse_updated_date, table_rows
from app.sources.base import RegisterSource, Snapshot, SourceError, SponsorRecord

URL = "https://www.nyidanmark.dk/en-GB/Words-and-concepts/SIRI/Certified-companies"
ROUTE = "Fast-track certified"
HEADER = ("name of company", "cvr")


class DKFastTrackCompanies(RegisterSource):
    key = "dk"
    country = "DK"
    display_name = "Denmark SIRI companies certified for the Fast-track scheme"
    homepage_url = URL

    def __init__(self, client: httpx.Client | None = None):
        super().__init__()
        self._owns_client = client is None
        self._client = client or default_client()

    def fetch(self) -> Iterator[SponsorRecord]:
        html = get_html(self._client, URL)
        rows = table_rows(html, HEADER)
        if not rows:
            raise SourceError(f"{URL}: certified-companies table is empty")
        self.snapshot = Snapshot(file_url=URL, published_at=parse_updated_date(html))
        for row in rows:
            name = clean(row[0]) if row else None
            if not name:
                continue
            cvr = clean(row[1]) if len(row) > 1 else None
            yield SponsorRecord(
                name=name, country=self.country, city=None, region=None, visa_route=ROUTE,
                tier=None, rating=None, source_url=URL,
                registration_id=cvr if cvr and cvr.isdigit() else None,
            )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
