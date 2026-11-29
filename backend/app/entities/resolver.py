"""Match source names (register rows, US petitioners) to canonical companies.

Pull model: we only ever ask "which canonical company, if any, is this source name?". Candidate
generation is blocked on the first BLOCK_CHARS characters of the key (so a typo later in the first
word, "goldmann sachs", still meets "goldman sachs"), which keeps matching ~140k register names
against a few thousand canonical keys cheap.

Outcomes per (source name, company):
- exact  - same key as the company name or an alias. Tier AUTO (merge) or REVIEW, see
           normalize.match_tier; always REVIEW if two companies share the key.
- prefix - the source key is a company key plus more words ("amazon web services" for
           "amazon"). Often a real subsidiary, often not ("apple green"). REVIEW, except a
           distinctive trusted brand plus only structural words ("netflix international",
           "google europe"), which is AUTO.
- fuzzy  - near-identical spelling (rapidfuzz ratio >= FUZZY_CUTOFF). REVIEW.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.entities.normalize import (
    AUTO,
    REVIEW,
    STRUCTURAL_QUALIFIERS,
    company_key,
    match_tier,
    prefix_plausible,
)
from app.models import CanonicalCompany, CompanyAlias, CompanyList

FUZZY_CUTOFF = 92
PREFIX_SCORE = 90.0
BLOCK_CHARS = 4


def _block(key: str) -> str:
    return key[:BLOCK_CHARS]


@dataclass(frozen=True, slots=True)
class Candidate:
    company_id: int
    method: str  # exact | prefix | fuzzy
    score: float
    tier: str  # auto | review
    matched_key: str  # the canonical/alias key that matched


class Resolver:
    def __init__(self, entries: Iterable[tuple[int, Iterable[str]]], trusted: Iterable[int] = ()):
        """entries: (company_id, keys), where keys are the company's name key and alias keys.
        trusted: company ids whose distinctive single-word names may merge automatically
        (the curated tech list)."""
        self.trusted = set(trusted)
        self.key_to_ids: dict[str, set[int]] = defaultdict(set)
        for company_id, keys in entries:
            for key in keys:
                if key:
                    self.key_to_ids[key].add(company_id)
        self._by_block: dict[str, list[str]] = defaultdict(list)
        for key in self.key_to_ids:
            self._by_block[_block(key)].append(key)

    @classmethod
    def from_db(cls, session: Session, seeded_only: bool = True) -> "Resolver":
        """Index canonical companies (by default only those on a seed list) with their aliases."""
        from app.entities.seeds import SEED_LISTS

        q = select(CanonicalCompany.id, CanonicalCompany.name_key)
        if seeded_only:
            q = q.where(
                CanonicalCompany.id.in_(
                    select(CompanyList.company_id).where(CompanyList.list_key.in_(SEED_LISTS))
                )
            )
        keys: dict[int, set[str]] = {cid: {k} for cid, k in session.execute(q)}
        for cid, alias_key in session.execute(
            select(CompanyAlias.company_id, CompanyAlias.alias_key).where(
                CompanyAlias.company_id.in_(keys)
            )
        ):
            keys[cid].add(alias_key)
        trusted = session.scalars(
            select(CompanyList.company_id).where(CompanyList.list_key == "tech")
        ).all()
        return cls(keys.items(), trusted)

    def __len__(self) -> int:
        return len({cid for ids in self.key_to_ids.values() for cid in ids})

    def match_key(self, key: str) -> list[Candidate]:
        if not key:
            return []
        found: dict[int, Candidate] = {}

        exact_ids = self.key_to_ids.get(key, set())
        for cid in exact_ids:
            tier = match_tier(key, cid in self.trusted) if len(exact_ids) == 1 else REVIEW
            found[cid] = Candidate(cid, "exact", 100.0, tier, key)

        others = list(self._by_block.get(_block(key), ()))
        # A key shorter than a block ("ibm", "3m", "hp") sits in its own block, apart from
        # "ibm services ..." (block "ibm "), so look its first word up directly.
        first = key.split(" ", 1)[0]
        if len(first) < BLOCK_CHARS and first != key and first in self.key_to_ids:
            others.append(first)
        for other in others:
            if other == key:
                continue
            prefix_tier = REVIEW
            if key.startswith(other + " "):
                if not prefix_plausible(key, other):
                    continue
                method, score = "prefix", PREFIX_SCORE
                # "<distinctive trusted brand> International/Europe/Global" is the same employer.
                extra = key[len(other):].split()
                ids = self.key_to_ids[other]
                if (
                    len(ids) == 1
                    and all(t in STRUCTURAL_QUALIFIERS for t in extra)
                    and match_tier(other, next(iter(ids)) in self.trusted) == AUTO
                ):
                    prefix_tier = AUTO
            else:
                score = fuzz.ratio(key, other)
                if score < FUZZY_CUTOFF:
                    continue
                method = "fuzzy"
            for cid in self.key_to_ids[other]:
                if cid not in found or found[cid].score < score:
                    tier = prefix_tier if method == "prefix" else REVIEW
                    found[cid] = Candidate(cid, method, float(score), tier, other)

        return sorted(found.values(), key=lambda c: (-c.score, c.company_id))

    def match_name(self, name: str) -> list[Candidate]:
        return self.match_key(company_key(name))

    def best(self, name: str) -> Candidate | None:
        """The single auto-mergeable match for a name, if there is exactly one."""
        auto = [c for c in self.match_name(name) if c.tier == AUTO]
        return auto[0] if len(auto) == 1 else None
