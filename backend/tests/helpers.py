"""Shared test helpers: a fixed clock, an in-memory source, and account rows."""

from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import AuthSession, AuthUser, utcnow
from app.sources import RegisterSource, Snapshot, SourceError, SponsorRecord

T0 = datetime(2026, 11, 1, 6, 0, tzinfo=timezone.utc)


def day(n: int) -> datetime:
    return T0 + timedelta(days=n)


def rec(name: str, city: str | None = "London", route: str = "Skilled Worker", region: str | None = None,
        rating: str = "A", country: str = "GB", registration_id: str | None = None) -> SponsorRecord:
    return SponsorRecord(name=name, country=country, city=city, region=region, visa_route=route,
                         tier="Worker", rating=rating, source_url="https://example.org/register",
                         registration_id=registration_id)


class ListSource(RegisterSource, register=False):
    key = "test"
    country = "GB"
    display_name = "Test register"
    homepage_url = "https://example.org/register"

    def __init__(self, records: list[SponsorRecord], fail_after: int | None = None):
        super().__init__()
        self.records = records
        self.fail_after = fail_after

    def fetch(self) -> Iterator[SponsorRecord]:
        self.snapshot = Snapshot(file_url="https://example.org/register.csv", published_at=T0)
        for i, r in enumerate(self.records):
            if i == self.fail_after:
                raise SourceError("connection reset mid-download")
            yield r


# -- account tables (valid on SQLite and Postgres alike) --

def add_user(s: Session, uid: str, email: str, name: str | None = None, now: datetime | None = None) -> None:
    now = now or utcnow()
    s.add(AuthUser(id=uid, name=name or uid, email=email, email_verified=True, created_at=now, updated_at=now))
    s.flush()


def add_session(s: Session, sid: str, uid: str, token: str, expires: datetime | None = None,
                now: datetime | None = None) -> None:
    now = now or utcnow()
    s.add(AuthSession(id=sid, user_id=uid, token=token, expires_at=expires or now + timedelta(days=1),
                      created_at=now, updated_at=now))
    s.flush()
