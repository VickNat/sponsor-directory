"""Normalised storage schema.

A *company* is one sponsoring organisation at one location in one country. A *licence* is that
company's permission to sponsor on one visa route. The UK register has one row per
(organisation, town, route), so one company usually has one licence but can have several.

Both companies and licences are soft-deleted: when they disappear from the source they are marked
``removed`` (with ``removed_at``) and are never deleted, so the directory keeps a history.
"""

import enum
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Deterministic constraint names keep Alembic migrations identical on SQLite and Postgres.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Timezone-aware UTC datetimes on every backend.

    Postgres stores ``timestamptz`` natively. SQLite has no timezone support, so values are stored
    as naive UTC and re-tagged as UTC on the way out. Naive datetimes are rejected on write so a
    local-time value can never slip in.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime given to a UTCDateTime column")
        value = value.astimezone(timezone.utc)
        return value if dialect.name == "postgresql" else value.replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class Status(str, enum.Enum):
    active = "active"
    removed = "removed"


class RunStatus(str, enum.Enum):
    running = "running"
    success = "success"
    failed = "failed"


class ChangeEntity(str, enum.Enum):
    company = "company"
    licence = "licence"


class ChangeKind(str, enum.Enum):
    added = "added"
    removed = "removed"
    readded = "readded"  # was removed, now present again


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    # VARCHAR + CHECK rather than a native Postgres ENUM, so adding a value is a cheap migration.
    return Enum(
        cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=16,
        values_callable=lambda e: [m.value for m in e],
    )


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(64))
    country: Mapped[str] = mapped_column(String(2))  # ISO 3166-1 alpha-2
    name: Mapped[str] = mapped_column(String(512))  # display form, as the source spells it
    city: Mapped[str | None] = mapped_column(String(256))
    region: Mapped[str | None] = mapped_column(String(256))
    registration_id: Mapped[str | None] = mapped_column(String(32))  # NL KvK / DK CVR
    source_url: Mapped[str] = mapped_column(String(1024))
    first_seen: Mapped[datetime] = mapped_column(UTCDateTime())
    last_seen: Mapped[datetime] = mapped_column(UTCDateTime())
    removed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    status: Mapped[Status] = mapped_column(_enum(Status, "company_status"), default=Status.active)

    # Identity keys: casefolded, whitespace-collapsed name/city (see app.normalize.key).
    # city_key is '' rather than NULL when the city is unknown, because NULLs never collide in a
    # unique constraint and duplicates would slip through. Registers with no town but a company
    # number (NL, DK) use "#<number>" here, so same-name entries with different numbers stay apart.
    name_key: Mapped[str] = mapped_column(String(512))
    city_key: Mapped[str] = mapped_column(String(256), default="")

    licences: Mapped[list["Licence"]] = relationship(
        back_populates="company", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        UniqueConstraint("country", "name_key", "city_key", name="uq_companies_identity"),
        Index("ix_companies_source_status", "source", "status"),
        Index("ix_companies_country_status", "country", "status"),
        Index("ix_companies_status_name", "status", "name_key"),  # default listing order
        Index("ix_companies_first_seen", "first_seen"),
        Index("ix_companies_removed_at", "removed_at"),
    )


class Licence(Base):
    __tablename__ = "licences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    visa_route: Mapped[str] = mapped_column(String(128))  # as named by the source
    tier: Mapped[str | None] = mapped_column(String(64))  # UK: "Worker" / "Temporary Worker"
    rating: Mapped[str | None] = mapped_column(String(64))  # UK: "A", "B", "A (Premium)", ...
    first_seen: Mapped[datetime] = mapped_column(UTCDateTime())
    last_seen: Mapped[datetime] = mapped_column(UTCDateTime())
    removed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    status: Mapped[Status] = mapped_column(_enum(Status, "licence_status"), default=Status.active)

    company: Mapped[Company] = relationship(back_populates="licences")

    __table_args__ = (
        UniqueConstraint("company_id", "visa_route", name="uq_licences_company_route"),
        # Covers "companies with an active licence on route X" without touching the table.
        Index("ix_licences_route_status", "visa_route", "status", "company_id"),
    )


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    status: Mapped[RunStatus] = mapped_column(_enum(RunStatus, "run_status"))
    rows_fetched: Mapped[int] = mapped_column(Integer, default=0)
    added: Mapped[int] = mapped_column(Integer, default=0)  # companies added or re-added
    removed: Mapped[int] = mapped_column(Integer, default=0)  # companies removed
    error: Mapped[str | None] = mapped_column(Text)
    # What was fetched: the resolved file URL and the source's own publication timestamp.
    source_file_url: Mapped[str | None] = mapped_column(String(1024))
    source_published_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    __table_args__ = (Index("ix_ingestion_runs_source_started", "source", "started_at"),)


class ChangeEvent(Base):
    """Append-only log of additions/removals, written by ingestion and read by GET /changes."""

    __tablename__ = "change_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("ingestion_runs.id"))
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    entity: Mapped[ChangeEntity] = mapped_column(_enum(ChangeEntity, "change_entity"))
    kind: Mapped[ChangeKind] = mapped_column(_enum(ChangeKind, "change_kind"))
    visa_route: Mapped[str | None] = mapped_column(String(128))  # set when entity == licence
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime())

    __table_args__ = (
        Index("ix_change_events_occurred_entity", "occurred_at", "entity"),
        Index("ix_change_events_company", "company_id"),
    )


# =================================================================================================
# v2 canonical layer. The tables above are the *source* layer: what each register says, with
# change detection. The tables below resolve those records (and US filings) into one canonical
# company per real-world employer. See app/entities/.
# =================================================================================================


class ReviewStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class CanonicalCompany(Base):
    __tablename__ = "canonical_companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String(512))
    name_key: Mapped[str] = mapped_column(String(512))  # app.entities.normalize.company_key
    # Set for companies created from a seed list; stable identity across re-seeding.
    seed_key: Mapped[str | None] = mapped_column(String(512), unique=True)
    hq_country: Mapped[str | None] = mapped_column(String(2))
    hq_region: Mapped[str | None] = mapped_column(String(64))  # US: 2-letter state code
    is_tech: Mapped[bool] = mapped_column(Boolean, default=False)
    sector: Mapped[str | None] = mapped_column(String(128))  # e.g. GICS sector for S&P 500
    # software | hardware | it_services | fintech (app.entities.seeds.SEGMENTS), tech companies only
    tech_segment: Mapped[str | None] = mapped_column(String(32))
    ticker: Mapped[str | None] = mapped_column(String(16))
    website: Mapped[str | None] = mapped_column(String(1024))
    careers_url: Mapped[str | None] = mapped_column(String(1024))
    # Denormalised from sponsorship_signals: ISO codes where it can sponsor now, sorted and
    # comma-joined ("DK,GB,US"), '' if nowhere. See app.entities.presence.
    sponsor_countries: Mapped[str] = mapped_column(String(64), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)

    aliases: Mapped[list["CompanyAlias"]] = relationship(
        back_populates="company", cascade="all, delete-orphan", passive_deletes=True
    )
    lists: Mapped[list["CompanyList"]] = relationship(
        back_populates="company", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        Index("ix_canonical_companies_name_key", "name_key"),
        Index("ix_canonical_companies_is_tech", "is_tech"),
    )


class CompanyList(Base):
    """Membership of a curated list: "sp500", "tech" (and later e.g. "fortune500")."""

    __tablename__ = "company_lists"

    company_id: Mapped[int] = mapped_column(
        ForeignKey("canonical_companies.id", ondelete="CASCADE")
    )
    list_key: Mapped[str] = mapped_column(String(32))

    company: Mapped[CanonicalCompany] = relationship(back_populates="lists")

    __table_args__ = (
        PrimaryKeyConstraint("company_id", "list_key", name="pk_company_lists"),
        Index("ix_company_lists_list_key", "list_key"),
    )


class CompanyAlias(Base):
    """A name this company is known or files under. alias_key is what matching compares."""

    __tablename__ = "company_aliases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("canonical_companies.id", ondelete="CASCADE")
    )
    alias: Mapped[str] = mapped_column(String(512))
    alias_key: Mapped[str] = mapped_column(String(512))
    source: Mapped[str] = mapped_column(String(32))  # seed | uk_register | nl_ind | us_uscis | manual

    company: Mapped[CanonicalCompany] = relationship(back_populates="aliases")

    __table_args__ = (
        UniqueConstraint("company_id", "alias_key", name="uq_company_aliases_company_key"),
        Index("ix_company_aliases_alias_key", "alias_key"),
    )


class CompanySourceLink(Base):
    """Which canonical company a source-register record belongs to (at most one)."""

    __tablename__ = "company_source_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("canonical_companies.id", ondelete="CASCADE")
    )
    source_company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), unique=True
    )
    method: Mapped[str] = mapped_column(String(16))  # exact | alias | approved | manual | singleton
    score: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    __table_args__ = (Index("ix_company_source_links_company", "company_id"),)


class SponsorshipSignal(Base):
    """One piece of evidence that a company sponsors in a country.

    year = 0 means "current status" (registers); US filings carry the fiscal year. US volumes are
    USCIS *decisions*, not filings: approvals_new = new-employment approvals, approvals_total = all
    approval categories, denials_total = all denial categories.
    """

    __tablename__ = "sponsorship_signals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("canonical_companies.id", ondelete="CASCADE")
    )
    source: Mapped[str] = mapped_column(String(32))  # uk_register | nl_ind | dk_siri | us_uscis
    country: Mapped[str] = mapped_column(String(2))
    can_sponsor: Mapped[bool] = mapped_column(Boolean, default=True)
    year: Mapped[int] = mapped_column(Integer, default=0)
    approvals_new: Mapped[int | None] = mapped_column(Integer)
    approvals_total: Mapped[int | None] = mapped_column(Integer)
    denials_total: Mapped[int | None] = mapped_column(Integer)
    median_salary: Mapped[int | None] = mapped_column(Integer)  # reserved (DOL LCA, not in v2)
    details: Mapped[dict | None] = mapped_column(JSON)  # e.g. UK routes/ratings, petitioner names
    source_url: Mapped[str | None] = mapped_column(String(1024))
    last_updated: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    __table_args__ = (
        UniqueConstraint("company_id", "source", "country", "year", name="uq_signals_identity"),
        Index("ix_sponsorship_signals_country_source", "country", "source"),
    )


class MatchCandidate(Base):
    """A proposed source-name -> canonical-company match waiting for (or after) human review.

    Decisions persist, so re-running matching never re-asks about a rejected pair.
    """

    __tablename__ = "match_candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("canonical_companies.id", ondelete="CASCADE")
    )
    source: Mapped[str] = mapped_column(String(32))
    source_ref: Mapped[str] = mapped_column(String(128))  # source record id or petitioner name
    source_name: Mapped[str] = mapped_column(String(512))
    method: Mapped[str] = mapped_column(String(16))  # exact | prefix | fuzzy
    score: Mapped[float] = mapped_column(Float)
    status: Mapped[ReviewStatus] = mapped_column(
        _enum(ReviewStatus, "review_status"), default=ReviewStatus.pending
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    __table_args__ = (
        UniqueConstraint("company_id", "source", "source_ref", name="uq_match_candidates_pair"),
        Index("ix_match_candidates_status", "status"),
    )


class USCISPetitioner(Base):
    """An exact H-1B petitioner name (as USCIS spells it) belonging to a canonical company.

    The USCIS H-1B Employer Data Hub can only be queried by exact petitioner name, and one
    company files under several (e.g. "AMAZON.COM SERVICES LLC", "AMAZON WEB SERVICES INC").
    """

    __tablename__ = "uscis_petitioners"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("canonical_companies.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(256), unique=True)
    state: Mapped[str | None] = mapped_column(String(8))
    city: Mapped[str | None] = mapped_column(String(128))
    method: Mapped[str] = mapped_column(String(16))  # exact | prefix | exact+state | approved
    discovered_from: Mapped[str] = mapped_column(String(64))  # e.g. "archive FY2022-2023"
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    __table_args__ = (Index("ix_uscis_petitioners_company", "company_id"),)


class USCISPetitionerYear(Base):
    """USCIS decisions for one petitioner in one fiscal year (Oct-Sep), from a per-name query."""

    __tablename__ = "uscis_petitioner_years"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    petitioner_id: Mapped[int] = mapped_column(
        ForeignKey("uscis_petitioners.id", ondelete="CASCADE")
    )
    fiscal_year: Mapped[int] = mapped_column(Integer)
    approvals_new: Mapped[int] = mapped_column(Integer, default=0)
    approvals_total: Mapped[int] = mapped_column(Integer, default=0)
    denials_total: Mapped[int] = mapped_column(Integer, default=0)
    measures: Mapped[dict | None] = mapped_column(JSON)  # every measure, as published
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    __table_args__ = (
        UniqueConstraint("petitioner_id", "fiscal_year", name="uq_uscis_petitioner_years_fy"),
    )


class USCISTaxID(Base):
    """A USCIS "Tax ID" (last 4 digits of the employer's FEIN) one of a company's filing names used.

    The Tax ID survives spelling changes ("TATA CONSULTANCY SVCS LTD" -> "TATA CONSULTANCY SERVICES
    LIMITED"), and the hub can be filtered by it, so probing a company's Tax IDs per year finds the
    names it filed under in years no archive covers. Four digits are shared by unrelated employers,
    so a name found this way must still resolve to the company.
    """

    __tablename__ = "uscis_tax_ids"

    company_id: Mapped[int] = mapped_column(
        ForeignKey("canonical_companies.id", ondelete="CASCADE")
    )
    tax_id: Mapped[str] = mapped_column(String(8))
    approvals: Mapped[int] = mapped_column(Integer, default=0)  # most seen in one archive file
    discovered_from: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    __table_args__ = (
        PrimaryKeyConstraint("company_id", "tax_id", name="pk_uscis_tax_ids"),
        Index("ix_uscis_tax_ids_tax_id", "tax_id"),
    )


# =================================================================================================
# Open roles (app/jobs): postings from the public job-board APIs that companies publish through
# their applicant tracking system (Greenhouse, Ashby, Lever). Curated in app/seeds/job_boards.csv.
# =================================================================================================


class JobBoard(Base):
    """One company's public job board on an ATS, and how its last fetch went."""

    __tablename__ = "job_boards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("canonical_companies.id", ondelete="CASCADE"))
    ats: Mapped[str] = mapped_column(String(16))  # greenhouse | ashby | lever
    board: Mapped[str] = mapped_column(String(128))  # the ATS's board token / site name
    region: Mapped[str] = mapped_column(String(8), default="", server_default="")  # lever: "" or "eu"
    last_fetched_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_ok_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_error: Mapped[str | None] = mapped_column(Text)
    jobs_listed: Mapped[int] = mapped_column(Integer, default=0)  # everything on the board
    jobs_kept: Mapped[int] = mapped_column(Integer, default=0)  # in a country we cover

    __table_args__ = (
        UniqueConstraint("ats", "board", name="uq_job_boards_ats_board"),
        Index("ix_job_boards_company", "company_id"),
    )


class Job(Base):
    """An open role in a country we cover (GB, NL, DK, US). Removed when it leaves the board."""

    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    board_id: Mapped[int] = mapped_column(ForeignKey("job_boards.id", ondelete="CASCADE"))
    company_id: Mapped[int] = mapped_column(ForeignKey("canonical_companies.id", ondelete="CASCADE"))
    external_id: Mapped[str] = mapped_column(String(128))  # the ATS's id for the posting
    title: Mapped[str] = mapped_column(String(512))
    department: Mapped[str | None] = mapped_column(String(256))
    location: Mapped[str] = mapped_column(String(1024), default="")  # as the board shows it
    countries: Mapped[str] = mapped_column(String(32), default="")  # "GB,US", display order
    workplace: Mapped[str | None] = mapped_column(String(16))  # onsite | hybrid | remote
    url: Mapped[str] = mapped_column(String(1024))  # the posting on the company's own site/board
    posted_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    salary_min: Mapped[int | None] = mapped_column(Integer)
    salary_max: Mapped[int | None] = mapped_column(Integer)
    salary_currency: Mapped[str | None] = mapped_column(String(3))
    salary_interval: Mapped[str | None] = mapped_column(String(16))  # year | month | hour | ...
    # What the posting itself says (app.jobs.sponsorship): offered | not_offered | unclear | None
    # (silent), with the sentence that decided it; and whether it mentions relocation support.
    sponsorship: Mapped[str | None] = mapped_column(String(16))
    sponsorship_note: Mapped[str | None] = mapped_column(String(320))
    relocation: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # From the title (app.jobs.roles): software | data | infra | ... and intern | entry | mid | senior | lead.
    role_type: Mapped[str | None] = mapped_column(String(16))
    level: Mapped[str | None] = mapped_column(String(8))
    description: Mapped[str | None] = mapped_column(Text)  # the start of the posting's text (DESCRIPTION_MAX)
    first_seen: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    __table_args__ = (
        UniqueConstraint("board_id", "external_id", name="uq_jobs_board_external"),
        Index("ix_jobs_company", "company_id"),
        Index("ix_jobs_posted", "posted_at"),
        Index("ix_jobs_first_seen", "first_seen"),
        Index("ix_jobs_role_type", "role_type"),
        Index("ix_jobs_level", "level"),
    )


# =================================================================================================
# Accounts. Better Auth (frontend/src/lib/auth.ts) owns these rows; the API only reads users and
# sessions to know who is calling. Created by migration 0012.
# =================================================================================================


class AuthUser(Base):
    __tablename__ = "auth_user"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    image: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuthSession(Base):
    __tablename__ = "auth_session"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("auth_user.id", ondelete="CASCADE"))
    token: Mapped[str] = mapped_column(String(255), unique=True)
    # Better Auth writes dates itself (a Date in Postgres; text or a number in SQLite), so read
    # this raw and normalise in app.api.auth rather than through UTCDateTime.
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ip_address: Mapped[str | None] = mapped_column(Text)
    user_agent: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("ix_auth_session_user", "user_id"),)


class AuthAccount(Base):
    """A sign-in method linked to a user (Google, an email link...). Better Auth only."""

    __tablename__ = "auth_account"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("auth_user.id", ondelete="CASCADE"))
    account_id: Mapped[str] = mapped_column(Text)
    provider_id: Mapped[str] = mapped_column(String(64))
    access_token: Mapped[str | None] = mapped_column(Text)
    refresh_token: Mapped[str | None] = mapped_column(Text)
    id_token: Mapped[str | None] = mapped_column(Text)
    access_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refresh_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scope: Mapped[str | None] = mapped_column(Text)
    password: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("ix_auth_account_user", "user_id"),)


class AuthVerification(Base):
    """Short-lived sign-in tokens (email links). Better Auth only."""

    __tablename__ = "auth_verification"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    identifier: Mapped[str] = mapped_column(Text)
    value: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("ix_auth_verification_identifier", "identifier"),)


# =================================================================================================
# What a signed-in user keeps (migration 0013).
# =================================================================================================

SAVED_STATUSES = ("saved", "applied", "interviewing", "offer", "rejected")


class SavedJob(Base):
    """A role the user saved, with their application status and notes. The snapshot columns keep
    it readable after the role is filled and leaves the jobs table (job_id becomes NULL)."""

    __tablename__ = "saved_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("auth_user.id", ondelete="CASCADE"))
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("canonical_companies.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(512))
    company_name: Mapped[str] = mapped_column(String(512))
    location: Mapped[str] = mapped_column(String(1024), default="", server_default="")
    countries: Mapped[str] = mapped_column(String(32), default="", server_default="")
    url: Mapped[str] = mapped_column(String(1024))
    sponsorship: Mapped[str | None] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="saved", server_default="saved")
    notes: Mapped[str | None] = mapped_column(Text)
    applied_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    __table_args__ = (
        UniqueConstraint("user_id", "job_id", name="uq_saved_jobs_user_job"),
        Index("ix_saved_jobs_user", "user_id", "updated_at"),
    )


class WatchedCompany(Base):
    __tablename__ = "watched_companies"

    user_id: Mapped[str] = mapped_column(ForeignKey("auth_user.id", ondelete="CASCADE"))
    company_id: Mapped[int] = mapped_column(ForeignKey("canonical_companies.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=utcnow)  # roles after this are new

    __table_args__ = (PrimaryKeyConstraint("user_id", "company_id", name="pk_watched_companies"),)


ALERT_EMAIL = ("daily", "weekly", "off")


class JobAlert(Base):
    """A saved /jobs search. Roles first seen after seen_at are "new for you"."""

    __tablename__ = "job_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("auth_user.id", ondelete="CASCADE"))
    q: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str | None] = mapped_column(String(2))
    segment: Mapped[str | None] = mapped_column(String(16))
    sponsorship: Mapped[str] = mapped_column(String(16), default="likely")
    remote: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    relocation: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    role_type: Mapped[str | None] = mapped_column(String(16))
    level: Mapped[str | None] = mapped_column(String(8))
    email: Mapped[str] = mapped_column(String(8), default="daily")
    token: Mapped[str] = mapped_column(String(64), unique=True)  # private RSS feed, email unsubscribe
    seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    emailed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    __table_args__ = (Index("ix_job_alerts_user", "user_id"),)


class HiddenJob(Base):
    __tablename__ = "hidden_jobs"

    user_id: Mapped[str] = mapped_column(ForeignKey("auth_user.id", ondelete="CASCADE"))
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    __table_args__ = (PrimaryKeyConstraint("user_id", "job_id", name="pk_hidden_jobs"),)


class PartnerClick(Base):
    """Clicks on a partner link per day, placement and country. Counts only, nothing personal."""

    __tablename__ = "partner_clicks"

    day: Mapped[date] = mapped_column(Date)
    partner: Mapped[str] = mapped_column(String(32))
    placement: Mapped[str] = mapped_column(String(32))
    country: Mapped[str] = mapped_column(String(2), default="", server_default="")
    clicks: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    __table_args__ = (PrimaryKeyConstraint("day", "partner", "placement", "country", name="pk_partner_clicks"),)


class ApiKey(Base):
    """A personal API key. Only its SHA-256 hash is kept; `prefix` identifies it in lists."""

    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("auth_user.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(64))
    prefix: Mapped[str] = mapped_column(String(16))
    key_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    __table_args__ = (Index("ix_api_keys_user", "user_id"), UniqueConstraint("key_hash", name="uq_api_keys_hash"))


class RateCounter(Base):
    """Requests in one fixed window (a minute or a day) for one bucket (e.g. "key:12:min")."""

    __tablename__ = "rate_counters"

    bucket: Mapped[str] = mapped_column(String(80))
    window_start: Mapped[datetime] = mapped_column(UTCDateTime())
    count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    __table_args__ = (PrimaryKeyConstraint("bucket", "window_start", name="pk_rate_counters"),)


class UserPlan(Base):
    """Pro, until period_end (None: no end). No row means Free."""

    __tablename__ = "user_plans"

    user_id: Mapped[str] = mapped_column(ForeignKey("auth_user.id", ondelete="CASCADE"), primary_key=True)
    plan: Mapped[str] = mapped_column(String(16), default="pro", server_default="pro")
    source: Mapped[str] = mapped_column(String(16), default="manual", server_default="manual")
    period_end: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class ProWaitlist(Base):
    __tablename__ = "pro_waitlist"

    user_id: Mapped[str] = mapped_column(ForeignKey("auth_user.id", ondelete="CASCADE"), primary_key=True)
    country: Mapped[str] = mapped_column(String(2), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class BillingPayment(Base):
    """A Pro pass bought through the payment provider: grants `days` once, taken back on refund."""

    __tablename__ = "billing_payments"

    payment_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider: Mapped[str] = mapped_column(String(16), default="dodo", server_default="dodo")
    user_id: Mapped[str | None] = mapped_column(ForeignKey("auth_user.id", ondelete="SET NULL"))
    product_id: Mapped[str] = mapped_column(String(64))
    days: Mapped[int] = mapped_column(Integer)
    amount: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str | None] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(12), default="paid", server_default="paid")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    __table_args__ = (Index("ix_billing_payments_user", "user_id"),)

