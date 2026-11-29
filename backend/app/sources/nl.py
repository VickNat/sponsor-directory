"""Netherlands: IND public register of recognised sponsors (erkend referenten).

Two registers matter for work visas:
- Work: highly skilled migrants (kennismigranten, where recognition is mandatory), EU Blue Card,
  ICT, paid employment, seasonal work, work experience. ~13k employers.
- Research: researchers under Directive (EU) 2016/801 (recognition mandatory). ~165.

Each is a server-rendered HTML table: Organisation | KVK (Chamber of Commerce) number. There is
no town. The IND updates the registers monthly and states the date on the page. Reuse is
allowed with attribution (https://ind.nl/en/proclaimer), so source_url always points at the IND.
"""

from collections.abc import Iterator

import httpx

from app.normalize import clean
from app.sources._html import default_client, get_html, parse_updated_date, table_rows
from app.sources.base import RegisterSource, Snapshot, SourceError, SponsorRecord

BASE = "https://ind.nl/en/public-register-recognised-sponsors"
REGISTERS = [
    (f"{BASE}/public-register-work", "Recognised sponsor: work"),
    (f"{BASE}/public-register-research", "Recognised sponsor: research"),
]
HEADER = ("organisation", "kvk")


class NLRecognisedSponsors(RegisterSource):
    key = "nl"
    country = "NL"
    display_name = "Netherlands IND register of recognised sponsors (work, research)"
    homepage_url = BASE

    def __init__(self, client: httpx.Client | None = None):
        super().__init__()
        self._owns_client = client is None
        self._client = client or default_client()

    def fetch(self) -> Iterator[SponsorRecord]:
        # Fetch and parse every register before yielding anything: if one fails, the run fails
        # before any record is written, so a half register never marks employers as removed.
        batches, dates = [], []
        for url, route in REGISTERS:
            html = get_html(self._client, url)
            rows = table_rows(html, HEADER)
            if not rows:
                raise SourceError(f"{url}: register table is empty")
            batches.append((url, route, rows))
            if (d := parse_updated_date(html)) is not None:
                dates.append(d)
        self.snapshot = Snapshot(file_url=REGISTERS[0][0], published_at=max(dates) if dates else None)

        for url, route, rows in batches:
            for row in rows:
                name = clean(row[0]) if row else None
                if not name:
                    continue
                kvk = clean(row[1]) if len(row) > 1 else None
                yield SponsorRecord(
                    name=name, country=self.country, city=None, region=None, visa_route=route,
                    tier=None, rating=None, source_url=url,
                    registration_id=kvk if kvk and kvk.isdigit() else None,
                )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
