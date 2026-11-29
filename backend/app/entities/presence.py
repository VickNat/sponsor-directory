"""Keep canonical_companies.sponsor_countries in step with sponsorship_signals.

Listing and filtering by "can sponsor now" (and by country) is the hot path of GET /companies.
Reading it from a column on the company row avoids scanning ~140k signal rows per request.
Every code path that rebuilds signals calls refresh_sponsor_countries() afterwards.
"""

from collections import defaultdict

from sqlalchemy import bindparam, select, update
from sqlalchemy.orm import Session

from app.models import CanonicalCompany, SponsorshipSignal


def sponsor_countries_value(countries) -> str:
    return ",".join(sorted(set(countries)))


def refresh_sponsor_countries(session: Session) -> int:
    """Recompute where each company can sponsor now. Returns how many companies changed."""
    current: dict[int, set[str]] = defaultdict(set)
    for cid, country in session.execute(
        select(SponsorshipSignal.company_id, SponsorshipSignal.country)
        .where(SponsorshipSignal.can_sponsor.is_(True))
    ):
        current[cid].add(country)
    t = CanonicalCompany.__table__
    changes = [
        {"b_id": cid, "b_value": value}
        for cid, stored in session.execute(select(t.c.id, t.c.sponsor_countries))
        if (value := sponsor_countries_value(current.get(cid, ()))) != stored
    ]
    if changes:
        session.execute(
            update(t).where(t.c.id == bindparam("b_id"))
            .values(sponsor_countries=bindparam("b_value")),
            changes,
        )
    session.flush()
    return len(changes)
