"""Normalised storage schema.

A *company* is one sponsoring organisation at one location in one country. A *licence* is that
company's permission to sponsor on one visa route. The UK register has one row per
(organisation, town, route), so one company usually has one licence but can have several.

Both companies and licences are soft-deleted: when they disappear from the source they are marked
``removed`` (with ``removed_at``) and are never deleted, so the directory keeps a history.
"""

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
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
    source_url: Mapped[str] = mapped_column(String(1024))
    first_seen: Mapped[datetime] = mapped_column(UTCDateTime())
    last_seen: Mapped[datetime] = mapped_column(UTCDateTime())
    removed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    status: Mapped[Status] = mapped_column(_enum(Status, "company_status"), default=Status.active)

    # Identity keys: casefolded, whitespace-collapsed name/city (see app.normalize.key).
    # city_key is '' rather than NULL when the city is unknown, because NULLs never collide in a
    # unique constraint and duplicates would slip through.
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
