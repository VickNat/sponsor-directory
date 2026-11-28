"""Source registry. Importing this package imports every source module, which registers it."""

import importlib
import pkgutil

from app.sources.base import RegisterSource, Snapshot, SourceError, SponsorRecord

for _mod in pkgutil.iter_modules(__path__):
    if _mod.name != "base" and not _mod.name.startswith("_"):
        importlib.import_module(f"{__name__}.{_mod.name}")


def available_sources() -> dict[str, type[RegisterSource]]:
    return dict(RegisterSource._registry)


def get_source(key: str) -> type[RegisterSource]:
    try:
        return RegisterSource._registry[key]
    except KeyError:
        known = ", ".join(sorted(RegisterSource._registry)) or "none"
        raise KeyError(f"unknown source {key!r} (available: {known})") from None


__all__ = [
    "RegisterSource",
    "Snapshot",
    "SourceError",
    "SponsorRecord",
    "available_sources",
    "get_source",
]
