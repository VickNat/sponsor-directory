"""Company website and careers links.

- Careers links (and websites for companies outside the S&P 500) are curated in
  app/seeds/links.csv: hand-picked careers landing pages for every tech company and the biggest
  US sponsors.
- Websites for S&P 500 companies come from Wikidata (CC0), matched exactly by SEC CIK (property
  P5531), never by name. `links websites` refreshes app/seeds/websites.csv; production reads
  only that file, never Wikidata.
- `links check` loads every link once (honest user agent, first few KB only) so broken ones can
  be fixed before they ship.
"""

import csv
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from app.config import get_settings

SEED_DIR = Path(__file__).resolve().parent.parent / "seeds"
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
# Wikimedia's User-Agent policy requires a way to contact the operator.
WIKIDATA_USER_AGENT = "landfall-sponsor-directory/0.1 (https://github.com/VickNat/sponsor-directory)"


def read_links(path: Path = SEED_DIR / "links.csv") -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


def read_websites(path: Path = SEED_DIR / "websites.csv") -> dict[str, str]:
    """CIK (10 digits) -> website."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        return {r["cik"]: r["website"] for r in csv.DictReader(f) if r.get("website")}


def pad_cik(cik: str | None) -> str | None:
    digits = (cik or "").strip()
    return digits.zfill(10) if digits.isdigit() else None


def _best(urls: list[str]) -> str:
    """Wikidata often lists one site per country (apple.com/uk/, apple.com/de/...): prefer a
    bare domain root, then the shortest URL."""
    def rank(u: str) -> tuple[int, int, str]:
        parts = urlsplit(u)
        return (0 if parts.path in ("", "/") else 1, len(u), u)
    return sorted(urls, key=rank)[0].rstrip("/")


def wikidata_websites(ciks: list[str], client: httpx.Client, batch: int = 150) -> dict[str, str]:
    """CIK -> official website (P856) for companies Wikidata knows by SEC CIK (P5531)."""
    found: dict[str, list[str]] = defaultdict(list)
    for i in range(0, len(ciks), batch):
        values = " ".join(f'"{c}"' for c in ciks[i:i + batch])
        query = f"SELECT ?cik ?site WHERE {{ VALUES ?cik {{ {values} }} ?item wdt:P5531 ?cik; wdt:P856 ?site }}"
        resp = client.post(WIKIDATA_SPARQL, data={"query": query},
                           headers={"Accept": "application/sparql-results+json",
                                    "User-Agent": WIKIDATA_USER_AGENT})
        resp.raise_for_status()
        for b in resp.json()["results"]["bindings"]:
            found[b["cik"]["value"]].append(b["site"]["value"])
    return {cik: _best(urls) for cik, urls in found.items()}


def write_websites(sites: dict[str, str], names: dict[str, str], path: Path = SEED_DIR / "websites.csv") -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["cik", "name", "website"])
        for cik in sorted(sites, key=lambda c: names.get(c, "")):
            w.writerow([cik, names.get(cik, ""), sites[cik]])


# Statuses bot protection answers scripts with (406: Akamai/Cloudflare rules on headers).
BLOCKED_STATUSES = frozenset({401, 403, 405, 406, 429, 503, 999})


@dataclass
class LinkCheck:
    url: str
    status: int | None
    final_url: str | None
    verdict: str  # ok | blocked (the site refuses scripts; probably fine in a browser) | broken
    error: str | None = None


def check_url(client: httpx.Client, url: str) -> LinkCheck:
    try:
        with client.stream("GET", url) as resp:
            next(resp.iter_bytes(), b"")  # read a first chunk only
            code, final = resp.status_code, str(resp.url)
    except httpx.TimeoutException as exc:
        # Bot-protected sites often stall scripts instead of answering; a browser gets through.
        return LinkCheck(url, None, None, "blocked", f"{type(exc).__name__}: {exc}"[:200])
    except httpx.HTTPError as exc:
        return LinkCheck(url, None, None, "broken", f"{type(exc).__name__}: {exc}"[:200])
    if code < 400:
        verdict = "ok"
    elif code in BLOCKED_STATUSES:
        verdict = "blocked"
    else:
        verdict = "broken"
    return LinkCheck(url, code, final, verdict)


def check_urls(urls: list[str], concurrency: int = 6) -> list[LinkCheck]:
    s = get_settings()
    with httpx.Client(headers={"User-Agent": s.http_user_agent}, follow_redirects=True,
                      timeout=httpx.Timeout(20.0, connect=10.0)) as client:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            return list(pool.map(lambda u: check_url(client, u), urls))
