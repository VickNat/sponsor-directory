from datetime import datetime
from enum import Enum
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict

# Model enums (Status, RunStatus, ...) serialise as their plain string values.
EnumStr = Annotated[str, BeforeValidator(lambda v: v.value if isinstance(v, Enum) else v)]


class _Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LicenceOut(_Orm):
    visa_route: str
    tier: str | None
    rating: str | None
    status: EnumStr
    first_seen: datetime
    removed_at: datetime | None


class CompanyOut(_Orm):
    id: int
    name: str
    city: str | None
    region: str | None
    country: str
    status: EnumStr
    source: str
    source_url: str
    first_seen: datetime
    last_seen: datetime
    removed_at: datetime | None
    licences: list[LicenceOut]


class CompanyPage(BaseModel):
    items: list[CompanyOut]
    total: int
    page: int
    page_size: int
    pages: int


class StatusCounts(BaseModel):
    active: int = 0
    removed: int = 0
    total: int = 0


class CountryStats(StatusCounts):
    country: str


class RouteStats(BaseModel):
    country: str
    visa_route: str
    companies: int  # active companies holding an active licence on this route


class StatsOut(BaseModel):
    companies: StatusCounts
    licences: StatusCounts
    by_country: list[CountryStats]
    by_visa_route: list[RouteStats]


class CompanyRef(_Orm):
    id: int
    name: str
    city: str | None
    region: str | None
    country: str
    status: EnumStr


class ChangeOut(BaseModel):
    kind: str  # added | readded | removed
    entity: str  # company | licence
    visa_route: str | None
    occurred_at: datetime
    company: CompanyRef


class ChangeCounts(BaseModel):
    added: int  # includes re-added
    removed: int


class ChangesOut(BaseModel):
    since: datetime
    entity: str
    counts: ChangeCounts
    added: list[ChangeOut]
    removed: list[ChangeOut]
    limit: int


class RunOut(_Orm):
    id: int
    source: str
    status: EnumStr
    started_at: datetime
    finished_at: datetime | None
    rows_fetched: int
    added: int
    removed: int
    error: str | None
    source_file_url: str | None
    source_published_at: datetime | None


class SourceHealth(BaseModel):
    source: str
    country: str
    display_name: str
    homepage_url: str
    healthy: bool  # last run succeeded (or one is in progress after a success)
    last_run: RunOut | None
    last_success: RunOut | None


class SchedulerOut(BaseModel):
    enabled: bool
    next_refresh_at: datetime | None


class IngestionHealthOut(BaseModel):
    sources: list[SourceHealth]
    scheduler: SchedulerOut


class RefreshOut(BaseModel):
    status: str
    sources: list[str]
    poll: str
