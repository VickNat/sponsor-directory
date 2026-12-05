"""Read one company's public job board on Greenhouse, Ashby or Lever into plain postings.

The parsers are pure functions over each API's JSON, so they are tested without the network:

- Greenhouse Job Board API: GET boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true
  (content=true adds each job's offices and departments; many boards write only "Hybrid" as
  the location and put the city in the office)
- Ashby Job Postings API:   GET api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true
- Lever Postings API:       GET api.lever.co/v0/postings/{board}?mode=json (EU: api.eu.lever.co)

Only postings in a country we cover are kept; see app.jobs.locations.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx

from app.config import get_settings
from app.jobs.locations import countries_in, country_from_name
from app.jobs.sponsorship import html_to_text

ATS = ("greenhouse", "ashby", "lever")
MAX_BYTES = 80 * 2**20  # with descriptions, the biggest boards are tens of MB


class BoardError(RuntimeError):
    pass


@dataclass
class Posting:
    external_id: str
    title: str
    url: str
    location: str = ""
    countries: set[str] = field(default_factory=set)
    department: str | None = None
    workplace: str | None = None  # onsite | hybrid | remote
    posted_at: datetime | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str | None = None
    salary_interval: str | None = None
    text: str = ""  # plain-text description: classified (app.jobs.sponsorship), and its start stored


def board_url(ats: str, board: str, region: str = "") -> str:
    if ats == "greenhouse":
        return f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
    if ats == "ashby":
        return f"https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true"
    if ats == "lever":
        host = "api.eu.lever.co" if region == "eu" else "api.lever.co"
        return f"https://{host}/v0/postings/{board}?mode=json"
    raise ValueError(f"unknown ATS {ats!r}")


def _iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _workplace(value: str | None, location: str = "") -> str | None:
    v = (value or "").lower().replace("-", "").replace(" ", "")
    if v in ("onsite", "hybrid", "remote"):
        return v
    loc = location.lower()
    if "remote" in loc or "distributed" in loc:
        return "remote"
    if "hybrid" in loc:
        return "hybrid"
    return "onsite" if "in-office" in loc or "on-site" in loc or "onsite" in loc else None


def _interval(value: str | None) -> str | None:
    """"1 YEAR" (Ashby), "per-year-salary" (Lever) -> "year"."""
    v = (value or "").lower()
    return next((u for u in ("year", "month", "week", "day", "hour") if u in v), None)


_COST_CENTRE = re.compile(r"^\d{2,}\s+")  # "2316 Marketing - Partner" -> "Marketing - Partner"


def _clip(s: str | None, n: int) -> str | None:
    s = _COST_CENTRE.sub("", s.strip()) if s else s
    return s[:n] if s else s


def parse_greenhouse(data: dict) -> list[Posting]:
    out = []
    for j in data.get("jobs", []):
        loc = (j.get("location") or {}).get("name") or ""
        offices = "; ".join(o.get("location") or o.get("name") or "" for o in j.get("offices") or [])
        countries = countries_in(loc) | countries_in(offices)
        depts = [d.get("name") for d in j.get("departments") or [] if d.get("name")]
        out.append(Posting(
            external_id=str(j["id"]), title=j.get("title", "").strip(), url=j.get("absolute_url", ""),
            # "Hybrid" or "Distributed" says how, not where: show the offices instead.
            location=loc if countries_in(loc) or not offices else offices,
            countries=countries, department=_clip(depts[0] if depts else None, 256),
            workplace=_workplace(None, loc), posted_at=_iso(j.get("first_published") or j.get("updated_at")),
            text=html_to_text(j.get("content")),
        ))
    return out


def _ashby_salary(comp: dict | None) -> tuple[int | None, int | None, str | None, str | None]:
    for c in (comp or {}).get("summaryComponents") or []:
        if c.get("compensationType") == "Salary" and (c.get("minValue") or c.get("maxValue")):
            return c.get("minValue"), c.get("maxValue"), c.get("currencyCode"), _interval(c.get("interval"))
    return None, None, None, None


def parse_ashby(data: dict) -> list[Posting]:
    out = []
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        places = [j.get("location") or ""] + [s.get("location") or "" for s in j.get("secondaryLocations") or []]
        addresses = [j.get("address")] + [s.get("address") for s in j.get("secondaryLocations") or []]
        countries = set().union(*(countries_in(p) for p in places))
        for a in addresses:
            cc = country_from_name(((a or {}).get("postalAddress") or {}).get("addressCountry"))
            if cc:
                countries.add(cc)
        lo, hi, cur, interval = _ashby_salary(j.get("compensation"))
        loc = "; ".join(p for p in places if p)
        out.append(Posting(
            external_id=str(j["id"]), title=j.get("title", "").strip(), url=j.get("jobUrl", ""),
            location=loc, countries=countries, department=_clip(j.get("department"), 256),
            workplace=_workplace(j.get("workplaceType"), loc) or ("remote" if j.get("isRemote") else None),
            posted_at=_iso(j.get("publishedAt")),
            salary_min=lo, salary_max=hi, salary_currency=cur, salary_interval=interval,
            text=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml")),
        ))
    return out


def parse_lever(data: list) -> list[Posting]:
    out = []
    for j in data if isinstance(data, list) else []:
        cat = j.get("categories") or {}
        places = cat.get("allLocations") or ([cat["location"]] if cat.get("location") else [])
        countries = set().union(*(countries_in(p) for p in places)) if places else set()
        if cc := country_from_name(j.get("country")):
            countries.add(cc)
        loc = "; ".join(places)
        sal = j.get("salaryRange") or {}
        created = j.get("createdAt")
        out.append(Posting(
            external_id=str(j["id"]), title=(j.get("text") or "").strip(), url=j.get("hostedUrl", ""),
            location=loc, countries=countries, department=_clip(cat.get("team"), 256),
            workplace=_workplace(j.get("workplaceType"), loc),
            posted_at=datetime.fromtimestamp(created / 1000, timezone.utc) if created else None,
            salary_min=sal.get("min"), salary_max=sal.get("max"), salary_currency=sal.get("currency"),
            salary_interval=_interval(sal.get("interval")),
            text="\n".join(filter(None, [
                j.get("descriptionPlain") or "",
                *(f"{x.get('text', '')}\n{html_to_text(x.get('content'))}" for x in j.get("lists") or []),
                j.get("additionalPlain") or "",
            ])),
        ))
    return out


PARSERS = {"greenhouse": parse_greenhouse, "ashby": parse_ashby, "lever": parse_lever}


def client() -> httpx.Client:
    s = get_settings()
    return httpx.Client(
        headers={"User-Agent": s.http_user_agent, "Accept": "application/json"},
        timeout=httpx.Timeout(60.0, connect=15.0), follow_redirects=True,
        transport=httpx.HTTPTransport(retries=2),
    )


def fetch_board(http: httpx.Client, ats: str, board: str, region: str = "") -> list[Posting]:
    """Every posting on the board (all countries). Raises BoardError on any failure."""
    url = board_url(ats, board, region)
    try:
        resp = http.get(url)
    except httpx.HTTPError as exc:
        raise BoardError(f"{ats}/{board}: {type(exc).__name__}: {exc}") from exc
    if resp.status_code != 200:
        raise BoardError(f"{ats}/{board}: HTTP {resp.status_code}")
    if len(resp.content) > MAX_BYTES:
        raise BoardError(f"{ats}/{board}: response over {MAX_BYTES // 2**20} MB")
    try:
        return PARSERS[ats](resp.json())
    except (ValueError, KeyError, TypeError) as exc:
        raise BoardError(f"{ats}/{board}: unexpected response ({type(exc).__name__}: {exc})") from exc


def in_our_countries(postings: Iterable[Posting]) -> list[Posting]:
    return [p for p in postings if p.countries and p.url and p.title]
