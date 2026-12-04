"""Load seed lists (S&P 500 + curated tech) into canonical companies, de-duplicated.

Entries from both lists that share a key - the company name or any alias - become one company,
e.g. S&P "Alphabet Inc. (Class A)", "Alphabet Inc. (Class C)" and tech "Google" (alias
"Alphabet"). Re-running is idempotent: companies are keyed by seed_key.
"""

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.entities.links import pad_cik, read_links, read_websites
from app.entities.normalize import company_key
from app.models import (
    CanonicalCompany,
    CompanyAlias,
    CompanyList,
    CompanySourceLink,
    MatchCandidate,
    SponsorshipSignal,
    utcnow,
)

SEED_DIR = Path(__file__).resolve().parent.parent / "seeds"
SEED_LISTS = ("sp500", "tech")

TECH_SUB_INDUSTRIES = {"Interactive Media & Services", "Interactive Home Entertainment"}

US_STATE_CODES = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
    "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "Florida": "FL", "Georgia": "GA",
    "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS",
    "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA",
    "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO", "Montana": "MT",
    "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ",
    "New Mexico": "NM", "New York": "NY", "North Carolina": "NC", "North Dakota": "ND",
    "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI",
    "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT",
    "Vermont": "VT", "Virginia": "VA", "Washington": "WA", "West Virginia": "WV",
    "Wisconsin": "WI", "Wyoming": "WY", "District of Columbia": "DC", "D.C.": "DC",
}
US_STATES = set(US_STATE_CODES)
COUNTRIES = {
    "ireland": "IE", "united kingdom": "GB", "uk": "GB", "england": "GB", "scotland": "GB",
    "switzerland": "CH", "netherlands": "NL", "bermuda": "BM", "jersey": "JE", "canada": "CA",
    "germany": "DE", "france": "FR", "israel": "IL", "singapore": "SG", "luxembourg": "LU",
    "denmark": "DK", "sweden": "SE", "australia": "AU", "japan": "JP", "china": "CN",
}


def hq_country(location: str) -> str | None:
    """'Saint Paul, Minnesota' -> 'US'; 'Dublin, Ireland' -> 'IE'; unknown -> None."""
    loc = location.strip()
    if not loc or loc.lower() == "none":
        return None
    last = loc.split(",")[-1].strip()
    if last in US_STATES or loc.endswith("D.C."):
        return "US"
    return COUNTRIES.get(last.lower())


def hq_region(location: str) -> str | None:
    """US state code for an S&P 'City, State' location: 'Cupertino, California' -> 'CA'."""
    loc = location.strip()
    if loc.endswith("D.C."):
        return "DC"
    return US_STATE_CODES.get(loc.split(",")[-1].strip())


# Tech segments: the tech-first filter on the site. Keys are stored in
# canonical_companies.tech_segment; labels live in the frontend.
SEGMENTS = ("software", "hardware", "it_services", "fintech")
GICS_SEGMENTS = {
    "Application Software": "software", "Systems Software": "software",
    "Interactive Media & Services": "software", "Interactive Home Entertainment": "software",
    "Internet Services & Infrastructure": "software",
    "Semiconductors": "hardware", "Semiconductor Materials & Equipment": "hardware",
    "Technology Hardware, Storage & Peripherals": "hardware", "Electronic Components": "hardware",
    "Electronic Equipment & Instruments": "hardware", "Electronic Manufacturing Services": "hardware",
    "Communications Equipment": "hardware", "Technology Distributors": "hardware",
    "IT Consulting & Other Services": "it_services", "Data Processing & Outsourced Services": "it_services",
    "Transaction & Payment Processing Services": "fintech",
}
# Sector for curated companies outside the S&P 500 (which have no GICS sector of their own).
SEGMENT_SECTOR = {"software": "Information Technology", "hardware": "Information Technology",
                  "it_services": "Information Technology", "fintech": "Financials"}


@dataclass
class SeedCompany:
    name: str
    names: set[str] = field(default_factory=set)  # every name seen for it (incl. aliases)
    lists: set[str] = field(default_factory=set)
    hq_country: str | None = None
    hq_region: str | None = None
    is_tech: bool = False
    sector: str | None = None
    segment: str | None = None  # one of SEGMENTS, for tech companies
    ticker: str | None = None
    cik: str | None = None  # SEC CIK, 10 digits (S&P 500 companies)
    from_tech_list: bool = False

    def keys(self) -> set[str]:
        return {k for k in (company_key(n) for n in self.names | {self.name}) if k}


def read_sp500(path: Path = SEED_DIR / "sp500.csv") -> list[SeedCompany]:
    out = []
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            name = re.sub(r"\s*\(Class [A-Z]\)\s*$", "", r["Security"]).strip()
            out.append(
                SeedCompany(
                    name=name,
                    names={name},
                    lists={"sp500"},
                    hq_country=hq_country(r["Headquarters Location"]),
                    hq_region=hq_region(r["Headquarters Location"]),
                    is_tech=r["GICS Sector"] == "Information Technology"
                    or r["GICS Sub-Industry"] in TECH_SUB_INDUSTRIES
                    or GICS_SEGMENTS.get(r["GICS Sub-Industry"]) == "fintech",
                    sector=r["GICS Sector"] or None,
                    segment=GICS_SEGMENTS.get(r["GICS Sub-Industry"]),
                    cik=pad_cik(r.get("CIK")),
                    ticker=r["Symbol"] or None,
                )
            )
    return out


def _segment(value: str | None, name: str) -> str | None:
    seg = (value or "").strip() or None
    if seg is not None and seg not in SEGMENTS:
        raise ValueError(f"tech_companies.csv: {name!r} has unknown segment {seg!r}; use one of {SEGMENTS}")
    return seg


def read_tech(path: Path = SEED_DIR / "tech_companies.csv") -> list[SeedCompany]:
    out = []
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            aliases = {a.strip() for a in (r.get("aliases") or "").split(";") if a.strip()}
            out.append(
                SeedCompany(
                    name=r["name"].strip(),
                    names={r["name"].strip(), *aliases},
                    lists={"tech"},
                    hq_country=(r.get("hq_country") or "").strip().upper() or None,
                    is_tech=True,
                    segment=_segment(r.get("segment"), r["name"]),
                    from_tech_list=True,
                )
            )
    return out


def read_aliases(path: Path = SEED_DIR / "aliases.csv") -> dict[str, set[str]]:
    """Extra names for seed companies from any list (S&P names often differ from the names a
    company files under, e.g. "Dow Inc." files as "The Dow Chemical Company"). Keyed by the
    company_key of the seed's name."""
    out: dict[str, set[str]] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            aliases = {a.strip() for a in (r.get("aliases") or "").split(";") if a.strip()}
            if (key := company_key(r["name"])) and aliases:
                out.setdefault(key, set()).update(aliases)
    return out


def with_aliases(entries: list[SeedCompany], aliases: dict[str, set[str]]) -> list[SeedCompany]:
    for e in entries:
        e.names |= aliases.get(company_key(e.name), set())
    return entries


def merge_seeds(entries: list[SeedCompany]) -> tuple[list[SeedCompany], list[list[str]]]:
    """Union entries that share any key. Returns merged companies and the merge groups (>1)."""
    parent = list(range(len(entries)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner: dict[str, int] = {}
    for i, e in enumerate(entries):
        for k in e.keys():
            if k in owner:
                parent[find(i)] = find(owner[k])
            else:
                owner[k] = i

    groups: dict[int, list[SeedCompany]] = {}
    for i, e in enumerate(entries):
        groups.setdefault(find(i), []).append(e)

    merged, merge_log = [], []
    for members in groups.values():
        # The curated tech name is the brand people search for ("Google", not "Alphabet").
        lead = next((m for m in members if m.from_tech_list), members[0])
        sp = next((m for m in members if "sp500" in m.lists), None)
        company = SeedCompany(
            name=lead.name,
            names=set().union(*(m.names for m in members)),
            lists=set().union(*(m.lists for m in members)),
            hq_country=lead.hq_country or (sp.hq_country if sp else None),
            hq_region=sp.hq_region if sp and (lead.hq_country or sp.hq_country) == "US" else None,
            is_tech=any(m.is_tech for m in members),
            # The curated segment wins (Amazon is "Broadline Retail" in GICS, software to us).
            segment=next((m.segment for m in members if m.from_tech_list and m.segment), None)
            or (sp.segment if sp else None),
            sector=(sp.sector if sp else None)
            or SEGMENT_SECTOR.get(next((m.segment for m in members if m.segment), "")),
            ticker=sp.ticker if sp else None,
            cik=sp.cik if sp else None,
            from_tech_list=any(m.from_tech_list for m in members),
        )
        merged.append(company)
        if len(members) > 1:
            merge_log.append(sorted(f"{m.name} [{'+'.join(sorted(m.lists))}]" for m in members))
    return merged, merge_log


@dataclass
class SeedReport:
    companies: int = 0
    created: int = 0
    updated: int = 0
    tech: int = 0
    sp500: int = 0
    both: int = 0
    aliases: int = 0
    dropped_from_lists: int = 0
    unmatched_links: list[str] = field(default_factory=list)
    merges: list[list[str]] = field(default_factory=list)


def load_seeds(session: Session) -> SeedReport:
    merged, merges = merge_seeds(with_aliases(read_sp500() + read_tech(), read_aliases()))
    report = SeedReport(merges=merges)
    # links.csv rows are matched to a seed by any of its names (key), like aliases.
    links_by_key = {company_key(r["name"]): r for r in read_links()}
    seed_keys = set().union(*(m.keys() for m in merged))
    report.unmatched_links = sorted(r["name"] for k, r in links_by_key.items() if k not in seed_keys)
    websites = read_websites()
    existing = {
        c.seed_key: c
        for c in session.scalars(select(CanonicalCompany).where(CanonicalCompany.seed_key.is_not(None)))
    }
    seen: set[str] = set()

    for s in merged:
        key = company_key(s.name)
        seen.add(key)
        company = existing.get(key)
        if company is None:
            company = CanonicalCompany(seed_key=key, created_at=utcnow())
            session.add(company)
            report.created += 1
        else:
            report.updated += 1
        company.canonical_name = s.name
        company.name_key = key
        company.hq_country = s.hq_country
        company.hq_region = s.hq_region
        company.is_tech = s.is_tech
        company.sector = s.sector
        company.tech_segment = s.segment if s.is_tech else None
        link = next((links_by_key[k] for k in sorted(s.keys()) if k in links_by_key), {})
        company.website = link.get("website") or websites.get(s.cik or "") or None
        company.careers_url = link.get("careers_url") or None
        company.ticker = s.ticker
        company.updated_at = utcnow()
        session.flush()

        session.execute(
            delete(CompanyList).where(
                CompanyList.company_id == company.id, CompanyList.list_key.in_(SEED_LISTS)
            )
        )
        session.add_all(CompanyList(company_id=company.id, list_key=lk) for lk in sorted(s.lists))

        # Seed aliases: every other name from the merged entries (alias_key unique per company).
        wanted = {}
        for n in sorted(s.names):
            k = company_key(n)
            if k and k != key:
                wanted.setdefault(k, n)
        have = {
            a.alias_key: a
            for a in session.scalars(
                select(CompanyAlias).where(
                    CompanyAlias.company_id == company.id, CompanyAlias.source == "seed"
                )
            )
        }
        for k, a in have.items():
            if k not in wanted:
                session.delete(a)
        for k, n in wanted.items():
            if k not in have:
                session.add(CompanyAlias(company_id=company.id, alias=n, alias_key=k, source="seed"))
        report.aliases += len(wanted)

        report.companies += 1
        report.tech += s.is_tech
        report.sp500 += "sp500" in s.lists
        report.both += {"sp500", "tech"} <= s.lists

    # Companies no longer produced by the seed files (removed from a list, or their key changed):
    # delete them if nothing refers to them yet; otherwise keep them as ordinary companies.
    for key, company in existing.items():
        if key in seen:
            continue
        referenced = any(
            session.scalar(select(model.id).where(model.company_id == company.id).limit(1))
            for model in (CompanySourceLink, SponsorshipSignal, MatchCandidate)
        )
        if referenced:
            session.execute(
                delete(CompanyList).where(
                    CompanyList.company_id == company.id, CompanyList.list_key.in_(SEED_LISTS)
                )
            )
            company.seed_key = None
        else:
            session.delete(company)
        report.dropped_from_lists += 1
    session.flush()
    return report
