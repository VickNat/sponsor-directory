"""Free and Pro: what each plan can do, and who has which.

Pro is bought as a pass (no automatic renewal): a row in user_plans with a period_end. Until
payments are switched on, passes are granted by hand (`cli plans grant`).
"""

from dataclasses import asdict, dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.config import Settings
from app.models import UserPlan, utcnow


@dataclass(frozen=True)
class Limits:
    alerts: int  # saved searches
    watched: int  # companies followed
    daily_email: bool  # alert emails daily (Free: weekly)
    csv_rows: int  # rows per CSV download
    api_per_day: int  # requests per personal API key
    partners: bool  # partner placements shown


def limits(plan: str, settings: Settings) -> Limits:
    if plan == "pro":
        return Limits(alerts=20, watched=100, daily_email=True, csv_rows=10_000,
                      api_per_day=settings.api_key_per_day_pro, partners=False)
    return Limits(alerts=3, watched=10, daily_email=False, csv_rows=settings.csv_free_rows,
                  api_per_day=settings.api_key_per_day, partners=True)


@dataclass(frozen=True)
class Plan:
    plan: str  # free | pro
    period_end: datetime | None
    limits: Limits

    def as_dict(self) -> dict:
        return {"plan": self.plan, "period_end": self.period_end, "limits": asdict(self.limits)}


def plan_for(session: Session, user_id: str, settings: Settings, now: datetime | None = None) -> Plan:
    row = session.get(UserPlan, user_id)
    now = now or utcnow()
    if row is not None and row.plan == "pro" and (row.period_end is None or row.period_end > now):
        return Plan("pro", row.period_end, limits("pro", settings))
    return Plan("free", None, limits("free", settings))
