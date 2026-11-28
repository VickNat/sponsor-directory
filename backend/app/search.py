"""Indexed name / location search, one interface over two backends.

SQLite: an FTS5 table ``companies_fts`` (trigram tokenizer) mirrors companies.name/city/region and
is kept in sync by triggers (migration 0002). Trigram matching gives case-insensitive *substring*
search ("soft" finds "Microsoft") served from the index.

Postgres: pg_trgm GIN indexes on name/city/region serve ``ILIKE '%term%'``.

Terms shorter than 3 characters can't use trigram indexes on either backend and fall back to a
plain LIKE scan, which is still fast enough at ~130k rows.
"""

from sqlalchemy import ColumnElement, case, column, or_, select, table, text

from app.models import Company
from app.normalize import key

MIN_INDEXED_LEN = 3
_fts = table("companies_fts", column("rowid"))


def normalise_term(term: str | None) -> str | None:
    if term is None:
        return None
    term = " ".join(term.split())
    return term or None


def escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _contains(col, term: str) -> ColumnElement[bool]:
    return col.ilike(f"%{escape_like(term)}%", escape="\\")


def _fts_phrase(columns: str, term: str) -> str:
    # A quoted FTS5 phrase is matched literally; embedded quotes are doubled.
    return f'{columns} : "{term.replace(chr(34), chr(34) * 2)}"'


def text_filters(dialect: str, q: str | None, location: str | None) -> list[ColumnElement[bool]]:
    """WHERE clauses for a name search ``q`` and a city/region substring ``location``."""
    q, location = normalise_term(q), normalise_term(location)
    filters: list[ColumnElement[bool]] = []

    if dialect == "sqlite":
        phrases = []
        if q and len(q) >= MIN_INDEXED_LEN:
            phrases.append(_fts_phrase("name", q))
        elif q:
            filters.append(_contains(Company.name, q))
        if location and len(location) >= MIN_INDEXED_LEN:
            phrases.append(_fts_phrase("{city region}", location))
        elif location:
            filters.append(or_(_contains(Company.city, location), _contains(Company.region, location)))
        if phrases:
            match = text("companies_fts MATCH :fts_query").bindparams(fts_query=" AND ".join(phrases))
            filters.append(Company.id.in_(select(_fts.c.rowid).where(match)))
        return filters

    # Postgres (pg_trgm) and anything else: ILIKE, index-backed where trigram indexes exist.
    if q:
        filters.append(_contains(Company.name, q))
    if location:
        filters.append(or_(_contains(Company.city, location), _contains(Company.region, location)))
    return filters


def prefix_rank(q: str | None):
    """Sort key putting names that *start* with the query first ("Acme Ltd" before "Bigacme")."""
    q = normalise_term(q)
    if not q:
        return None
    return case((Company.name_key.like(f"{escape_like(key(q))}%", escape="\\"), 0), else_=1)


def alembic_include_object(obj, name, type_, reflected, compare_to) -> bool:
    """Hide backend-specific search objects (not in the models) from autogenerate comparisons."""
    if type_ == "table" and name and name.startswith("companies_fts"):
        return False
    if type_ == "index" and name and name.endswith("_trgm"):
        return False
    return True

