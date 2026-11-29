"""Data-source abstraction.

To add a country: create one module in ``app/sources/`` with one ``RegisterSource`` subclass that
sets the class attributes below and implements ``fetch()``. Modules in this package are imported
automatically and concrete subclasses register themselves, so nothing else needs to change.
"""

import inspect
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar


class SourceError(RuntimeError):
    """The source could not be fetched or its format was not recognised.

    Ingestion treats this (and any other exception) as a failed run and leaves stored data alone.
    """


@dataclass(frozen=True, slots=True)
class SponsorRecord:
    """One licence row as published by a source, cleaned but not yet matched to stored data."""

    name: str
    country: str  # ISO 3166-1 alpha-2
    city: str | None
    region: str | None
    visa_route: str
    tier: str | None
    rating: str | None
    source_url: str
    #: National company number where the register gives one (NL KvK, DK CVR). Registers without
    #: a town use it as part of the record's identity.
    registration_id: str | None = None


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Which published file a fetch actually read, for the ingestion_runs audit trail."""

    file_url: str | None = None
    published_at: datetime | None = None  # the publisher's own timestamp, if it gives one


class RegisterSource(ABC):
    #: Stable identifier, used in the DB, the API and the CLI (e.g. "uk").
    key: ClassVar[str]
    #: ISO 3166-1 alpha-2 country code every record from this source belongs to.
    country: ClassVar[str]
    #: Human-readable name of the register.
    display_name: ClassVar[str]
    #: Public page describing the register; shown as each record's source link.
    homepage_url: ClassVar[str]

    _registry: ClassVar[dict[str, type["RegisterSource"]]] = {}
    _REQUIRED: ClassVar[tuple[str, ...]] = ("key", "country", "display_name", "homepage_url")

    def __init_subclass__(cls, register: bool = True, **kwargs):
        """``class Foo(RegisterSource, register=False)`` opts out (e.g. sources used in tests)."""
        super().__init_subclass__(**kwargs)
        if inspect.isabstract(cls) or not register:
            return
        missing = [attr for attr in cls._REQUIRED if not getattr(cls, attr, None)]
        if missing:
            raise TypeError(f"{cls.__name__} must define {', '.join(missing)}")
        if len(cls.country) != 2 or not cls.country.isupper():
            raise TypeError(f"{cls.__name__}.country must be an ISO alpha-2 code, got {cls.country!r}")
        existing = RegisterSource._registry.get(cls.key)
        if existing is not None and existing is not cls:
            raise TypeError(f"source key {cls.key!r} already used by {existing.__name__}")
        RegisterSource._registry[cls.key] = cls

    def __init__(self) -> None:
        #: Set by ``fetch()`` once it knows which file it is reading. Optional for subclasses.
        self.snapshot: Snapshot | None = None

    @abstractmethod
    def fetch(self) -> Iterable[SponsorRecord]:
        """Yield every current record. Must stream: callers never need the whole register in memory.

        Raise ``SourceError`` (or let any exception propagate) on failure; never yield partial data
        silently.
        """

    def close(self) -> None:
        """Release network clients etc. Override if needed."""
