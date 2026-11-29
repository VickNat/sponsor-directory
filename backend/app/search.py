"""Indexed name / location search, one interface over two backends.

SQLite: an FTS5 table ``companies_fts`` (trigram tokenizer) mirrors companies.name/city/region and
is kept in sync by triggers (migration 0002). Trigram matching gives case-insensitive *substring*
search ("soft" finds "Microsoft") served from the index.

Postgres: pg_trgm GIN indexes on name/city/region serve ``ILIKE '%term%'``.

Terms shorter than 3 characters can't use trigram indexes on either backend and fall back to a
plain LIKE scan, which is still fast enough at ~130k rows.
"""

from sqlalchemy import ColumnElement, Select, column, or_, select, table, text

from app.models import Company

MIN_INDEXED_LEN = 3
_fts = table("companies_fts", column("rowid"))


def normalise_term(term: str | None) -> str | None:
    if term is None:
        return None
    term = " ".join(term.split())
    return term or None


def escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _contains(dialect: str, col, term: str) -> ColumnElement[bool]:
    pattern = f"%{escape_like(term)}%"
    if dialect == "sqlite":
        # SQLite's LIKE already ignores (ASCII) case, exactly like lower() does, so ILIKE's
        # lower(col) LIKE lower(term) only adds a function call per row.
        return col.like(pattern, escape="\\")
    return col.ilike(pattern, escape="\\")


def _fts_phrase(columns: str, term: str) -> str:
    # A quoted FTS5 phrase is matched literally; embedded quotes are doubled.
    return f'{columns} : "{term.replace(chr(34), chr(34) * 2)}"'


def _split(dialect: str, q: str | None, location: str | None):
    """(ids served by the FTS index or None, remaining WHERE clauses on companies)."""
    q, location = normalise_term(q), normalise_term(location)
    filters: list[ColumnElement[bool]] = []

    if dialect == "sqlite":
        phrases = []
        if q and len(q) >= MIN_INDEXED_LEN:
            phrases.append(_fts_phrase("name", q))
        elif q:
            filters.append(_contains(dialect, Company.name, q))
        if location and len(location) >= MIN_INDEXED_LEN:
            phrases.append(_fts_phrase("{city region}", location))
        elif location:
            filters.append(or_(_contains(dialect, Company.city, location),
                               _contains(dialect, Company.region, location)))
        if phrases:
            match = text("companies_fts MATCH :fts_query").bindparams(fts_query=" AND ".join(phrases))
            return select(_fts.c.rowid).where(match), filters
        return None, filters

    # Postgres (pg_trgm) and anything else: ILIKE, index-backed where trigram indexes exist.
    if q:
        filters.append(_contains(dialect, Company.name, q))
    if location:
        filters.append(or_(_contains(dialect, Company.city, location),
                           _contains(dialect, Company.region, location)))
    return None, filters


def record_ids(dialect: str, q: str | None, location: str | None) -> Select | None:
    """A SELECT of register record ids (companies.id) matching ``q`` and ``location``.

    None when neither term is set. When the FTS index serves every term, this selects straight
    from the index: joining back to companies for nothing would cost more than the search itself.
    """
    ids, filters = _split(dialect, q, location)
    if ids is not None and not filters:
        return ids
    if ids is not None:
        filters.append(Company.id.in_(ids))
    return select(Company.id).where(*filters) if filters else None


def alembic_include_object(obj, name, type_, reflected, compare_to) -> bool:
    """Hide backend-specific search objects (not in the models) from autogenerate comparisons."""
    if type_ == "table" and name and name.startswith("companies_fts"):
        return False
    if type_ == "index" and name and name.endswith("_trgm"):
        return False
    return True

