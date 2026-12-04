"""Suggest job boards for sponsoring tech companies that don't have one yet. Prints evidence;
never writes job_boards.csv (a person checks each suggestion first).

Guesses the board name from the company name ("Scale AI" -> scaleai, scale-ai) and asks each ATS's
public API. Evidence: Greenhouse returns the board's company name; for Ashby and Lever we check
that the first postings mention the company.
"""

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.jobs import ats
from app.models import CanonicalCompany, JobBoard

_LEGAL = re.compile(r"\b(inc|corporation|corp|technologies|company|ltd|plc|holdings|group)\b\.?", re.I)


def board_guesses(name: str) -> list[str]:
    base = _LEGAL.sub("", name.lower())
    joined = re.sub(r"[^a-z0-9]", "", base)
    dashed = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    return list(dict.fromkeys(g for g in (joined, dashed) if g))


@dataclass
class Suggestion:
    company: str
    ats: str
    board: str
    region: str
    postings: int
    evidence: str


def _evidence(http: httpx.Client, ats_name: str, board: str, region: str, company: str, raw) -> str:
    if ats_name == "greenhouse":
        name = http.get(f"https://boards-api.greenhouse.io/v1/boards/{board}").json().get("name", "")
        return f"board name: {name!r}"
    jobs = raw.get("jobs", []) if isinstance(raw, dict) else raw
    text = " ".join((j.get("descriptionPlain") or "")[:3000] for j in jobs[:3])
    first = company.split()[0]
    return f"postings mention {first!r}: {bool(re.search(re.escape(first), text, re.I))}"


def suggest(session: Session, http: httpx.Client, concurrency: int = 4) -> list[Suggestion]:
    have = set(session.scalars(select(JobBoard.company_id)))
    companies = session.execute(
        select(CanonicalCompany.id, CanonicalCompany.canonical_name)
        .where(CanonicalCompany.is_tech.is_(True), CanonicalCompany.sponsor_countries != "")
        .order_by(CanonicalCompany.canonical_name)
    ).all()
    todo = [(cid, name) for cid, name in companies if cid not in have]
    tries = [("greenhouse", ""), ("ashby", ""), ("lever", ""), ("lever", "eu")]

    def probe(item) -> Suggestion | None:
        _, name = item
        for board in board_guesses(name):
            for ats_name, region in tries:
                try:
                    resp = http.get(ats.board_url(ats_name, board, region))
                    if resp.status_code != 200:
                        continue
                    raw = resp.json()
                    postings = ats.PARSERS[ats_name](raw)
                    if postings:
                        return Suggestion(name, ats_name, board, region, len(postings),
                                          _evidence(http, ats_name, board, region, name, raw))
                except (httpx.HTTPError, ValueError, KeyError, TypeError):
                    continue
        return None

    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        return [s for s in pool.map(probe, todo) if s]
