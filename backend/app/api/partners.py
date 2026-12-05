"""Partner links (affiliates such as Wise or IELTS, shown in a few places on the site; Pro hides
them). The site's /go/<partner> redirect reports each click here; we keep daily counts only.
Which partners exist, and where they link, lives in the frontend (src/lib/partners.ts).
"""

import re
from datetime import timedelta

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import SessionDep
from app.models import PartnerClick, utcnow

router = APIRouter(tags=["partners"])
PLACEMENTS = ("job_preview", "jobs_list", "company", "offer", "partners_page")
COUNTRIES = ("GB", "NL", "DK", "US")
KEY = re.compile(r"^[a-z0-9-]{1,32}$")


class ClickIn(BaseModel):
    partner: str = Field(max_length=32)
    placement: str = Field(max_length=32)
    country: str = Field(default="", max_length=2)


def record_click(session: Session, partner: str, placement: str, country: str) -> bool:
    if not KEY.match(partner) or placement not in PLACEMENTS:
        return False
    country = country.upper() if country.upper() in COUNTRIES else ""
    key = dict(day=utcnow().date(), partner=partner, placement=placement, country=country)
    row = session.scalar(select(PartnerClick).filter_by(**key).with_for_update())
    if row is None:
        session.add(PartnerClick(**key, clicks=1))
    else:
        row.clicks += 1
    session.commit()
    return True


@router.post("/partners/click", status_code=204)
def partner_click(body: ClickIn, session: SessionDep):
    """Count one click on a partner link. Unknown placements are ignored."""
    record_click(session, body.partner, body.placement, body.country)
    return Response(status_code=204)


def click_stats(session: Session, days: int = 30) -> list[tuple[str, str, int]]:
    """(partner, placement, clicks) over the last `days` days, most clicked first."""
    since = utcnow().date() - timedelta(days=days - 1)
    rows = session.execute(
        select(PartnerClick.partner, PartnerClick.placement, func.sum(PartnerClick.clicks).label("n"))
        .where(PartnerClick.day >= since).group_by(PartnerClick.partner, PartnerClick.placement)
        .order_by(func.sum(PartnerClick.clicks).desc(), PartnerClick.partner, PartnerClick.placement)
    ).all()
    return [(p, pl, int(n)) for p, pl, n in rows]
