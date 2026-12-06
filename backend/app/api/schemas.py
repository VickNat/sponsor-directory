from datetime import datetime
from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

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
    """A register record (source layer), as referenced by GET /changes."""

    id: int
    name: str
    city: str | None
    region: str | None
    country: str
    status: EnumStr
    canonical_id: int | None = None  # the company it belongs to: GET /companies/{canonical_id}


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


class SourceOut(BaseModel):
    """Public, cacheable freshness of one register (no run details: see /health/ingestion)."""

    source: str
    country: str
    display_name: str
    homepage_url: str
    published_at: datetime | None  # the register file's own date, when the source gives one
    checked_at: datetime | None  # when it was last fetched successfully


class RefreshOut(BaseModel):
    status: str
    sources: list[str]
    poll: str


# -- v2 canonical companies ----------------------------------------------------------------------


class USVolume(BaseModel):
    """USCIS H-1B decisions for one fiscal year (October to September), summed over filing names."""

    year: int
    approvals_new: int  # new-employment approvals (first-time H-1B hires)
    approvals_total: int  # every approval category, incl. continuations and change of employer
    denials_total: int


class CompanySummary(BaseModel):
    id: int
    name: str
    hq_country: str | None
    hq_region: str | None
    is_tech: bool
    segment: str | None  # tech segment: software | hardware | it_services | fintech
    sector: str | None
    lists: list[str]  # curated lists it is on: "sp500", "tech"
    status: str  # active: can sponsor somewhere now; inactive: no current sponsorship signal
    countries: list[str]  # where it can sponsor now (ISO codes)
    locations: list[str]  # register sites (UK towns), first few alphabetically
    routes: list[str]  # current register routes (UK/NL/DK), alphabetical
    us: USVolume | None  # in the page's us_year
    careers_url: str | None  # curated careers landing page (tech companies, big US sponsors)
    open_roles: int = 0  # roles on its public job board in GB/NL/DK/US (GET /jobs?company=id)


class CompanyListPage(BaseModel):
    items: list[CompanySummary]
    total: int
    page: int
    page_size: int
    pages: int
    us_year: int | None  # fiscal year behind `us`, min_us_approvals and sort=us_approvals


class CountryPresence(BaseModel):
    """What one source says about the company in one country."""

    country: str
    source: str  # uk_register | nl_ind | dk_siri | us_uscis
    can_sponsor: bool
    routes: list[str]
    ratings: list[str]
    locations: list[str]
    registration_ids: list[str]
    records: int | None  # register entries linked to the company (None for US)
    active_records: int | None
    source_url: str | None
    last_updated: datetime


class PetitionerOut(_Orm):
    name: str
    state: str | None
    city: str | None


class USDetail(BaseModel):
    latest: USVolume | None  # most recent fiscal year
    years: list[USVolume]  # oldest first
    petitioners: list[PetitionerOut]  # the exact names it files under at USCIS
    source_url: str
    last_updated: datetime | None


class RegisterRecordOut(BaseModel):
    id: int
    source: str
    country: str
    name: str
    city: str | None
    region: str | None
    registration_id: str | None
    status: str
    source_url: str
    first_seen: datetime
    last_seen: datetime
    removed_at: datetime | None
    licences: list[LicenceOut]


class CompanyDetail(BaseModel):
    id: int
    name: str
    hq_country: str | None
    hq_region: str | None
    is_tech: bool
    segment: str | None
    sector: str | None
    ticker: str | None
    website: str | None
    careers_url: str | None
    lists: list[str]
    aliases: list[str]
    status: str
    countries: list[CountryPresence]  # sponsoring countries first
    us: USDetail | None
    records: list[RegisterRecordOut]  # active first, capped; see records_total
    records_total: int
    open_roles: int = 0  # roles on its public job board in GB/NL/DK/US (GET /jobs?company=id)


class PetitionerTrend(BaseModel):
    name: str
    years: list[USVolume]


class TrendOut(BaseModel):
    company_id: int
    name: str
    source: str
    source_url: str
    years: list[USVolume]  # oldest first; empty when there is no US data
    by_petitioner: list[PetitionerTrend] | None  # with ?by=petitioner


class SectorCount(BaseModel):
    key: str
    count: int


class SectorsOut(BaseModel):
    """Well-known companies that sponsor now, by tech segment and by sector (GET /sectors)."""

    tech: int
    segments: list[SectorCount]  # in fixed order: software, hardware, it_services, fintech
    sectors: list[SectorCount]  # largest first


class NewEntry(BaseModel):
    """One country where a company newly appeared on the sponsor register."""

    country: str
    status: str  # new: first time on that country's register | returning: listed before, removed, back
    added_at: datetime
    routes: list[str]  # register routes it holds there now


class NewSponsor(BaseModel):
    id: int
    name: str
    hq_country: str | None
    is_tech: bool
    segment: str | None
    lists: list[str]
    countries: list[str]  # where it can sponsor now (every source, US included)
    added: list[NewEntry]  # latest first
    careers_url: str | None


class NewSponsorsOut(BaseModel):
    """Employers that became licensed to sponsor on a register (GET /new-sponsors)."""

    since: datetime
    days: int
    country: str | None
    total: int  # companies, notable + others
    by_country: dict[str, int]  # companies newly listed per country
    notable: list[NewSponsor]  # well-known (S&P 500 / curated tech): all of them
    others: list[NewSponsor]  # everyone else, latest first, up to `limit`
    others_total: int
    limit: int


class SitemapCompany(BaseModel):
    id: int
    name: str
    updated_at: datetime


class JobSalary(BaseModel):
    min: int | None
    max: int | None
    currency: str | None
    interval: str | None  # year | month | hour | ...


class JobCompany(BaseModel):
    id: int
    name: str
    is_tech: bool
    segment: str | None


class JobOut(BaseModel):
    id: int
    title: str
    department: str | None
    location: str
    countries: list[str]  # where the role is (of GB, NL, DK, US)
    workplace: str | None  # onsite | hybrid | remote
    url: str  # the posting on the company's own board: apply there
    posted_at: datetime | None
    first_seen: datetime  # when we first saw it on the board ("new since your last visit")
    role_type: str | None = None  # software | data | infra | hardware | product | design | sales | marketing | business | other
    level: str | None = None  # intern | entry | mid | senior | lead
    salary: JobSalary | None
    sponsorship: str | None  # what the posting says: offered | not_offered | unclear | None (silent)
    sponsorship_note: str | None  # the sentence that says it
    relocation: bool
    licensed_in: list[str]  # of the role's countries, where the company is licensed to sponsor now
    company: JobCompany


class JobDetail(JobOut):
    description: str | None  # the start of the posting (up to 3,000 characters); the full text is at `url`
    last_seen: datetime


class SitemapJob(BaseModel):
    id: int
    title: str
    company: str
    last_seen: datetime


class JobsPage(BaseModel):
    items: list[JobOut]
    total: int
    page: int
    page_size: int
    pages: int
    countries: dict[str, int]  # matches per country under the other filters (for the country chips)
    totals: dict[str, int] = {}  # matches per sponsorship view (likely, offered, any) under the other filters
    employers: int = 0  # distinct companies among the matches


class CareersSite(BaseModel):
    """A sponsoring tech company whose roles live on its own careers site, not a board we read."""

    id: int
    name: str
    segment: str | None
    careers_url: str
    countries: list[str]  # where it can sponsor now
    us_hires: int | None  # new H-1B hires in the latest fiscal year, for scale


class SavedJobOut(BaseModel):
    id: int
    job_id: int | None  # None once the role has been filled and left its board
    open: bool
    company_id: int | None
    title: str
    company_name: str
    location: str
    countries: list[str]
    url: str
    sponsorship: str | None
    status: str  # saved | applied | interviewing | offer | rejected
    notes: str | None
    applied_at: datetime | None
    created_at: datetime
    updated_at: datetime


class SavedJobUpdate(BaseModel):
    status: str | None = None
    notes: str | None = None


class MarksOut(BaseModel):
    """What the signed-in user has done with the roles and companies on a page."""

    saved: dict[int, SavedJobOut]  # job id -> the saved entry
    hidden: list[int]
    watched: list[int]


class HiddenJobOut(BaseModel):
    job_id: int
    title: str
    company_id: int
    company_name: str


class WatchedCompanyOut(BaseModel):
    id: int
    name: str
    segment: str | None
    countries: list[str]
    open_roles: int
    watched_at: datetime


# -- job alerts ----------------------------------------------------------------------------------


class AlertFilters(BaseModel):
    """A /jobs search, as saved in an alert."""

    q: str | None = Field(default=None, max_length=100)
    country: str | None = None  # GB | NL | DK | US
    segment: Literal["tech", "software", "hardware", "it_services", "fintech"] | None = None
    sponsorship: Literal["likely", "offered", "any"] = "likely"
    remote: bool = False
    relocation: bool = False
    role_type: Literal["software", "data", "infra", "hardware", "product", "design", "sales", "marketing", "business",
                       "other"] | None = None
    level: Literal["intern", "entry", "mid", "senior", "lead"] | None = None


class AlertOut(AlertFilters):
    id: int
    label: str  # "Designer · UK · Can sponsor"
    email: str  # daily | weekly | off
    token: str  # private RSS feed: /feeds/alerts/{token}
    new: int  # roles first seen since the user last looked
    seen_at: datetime
    created_at: datetime


class AlertUpdate(BaseModel):
    email: Literal["daily", "weekly", "off"] | None = None


class InboxGroup(BaseModel):
    new: int
    items: list[JobOut]  # the newest few of them


class InboxAlert(InboxGroup):
    alert: AlertOut


class InboxCompany(InboxGroup):
    company: JobCompany
    seen_at: datetime


class InboxOut(BaseModel):
    new: int  # across alerts and watched companies (a role in two groups counts twice)
    alerts: list[InboxAlert]
    companies: list[InboxCompany]  # watched companies with new roles


class InboxSeen(BaseModel):
    alert_id: int | None = None
    company_id: int | None = None  # neither: everything


class AlertFeed(BaseModel):
    label: str
    items: list[JobOut]

