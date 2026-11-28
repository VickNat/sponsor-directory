"""Text clean-up shared by every source and by ingestion."""

import unicodedata


def clean(value: str | None) -> str | None:
    """Collapse runs of whitespace and trim. Empty → None. Keeps the original casing for display."""
    if value is None:
        return None
    collapsed = " ".join(value.split())
    return collapsed or None


def key(value: str | None) -> str:
    """Identity key used for matching across runs: NFKC, whitespace-collapsed, casefolded.

    Deliberately does *not* strip legal suffixes ("Ltd", "Limited") or punctuation: two entries that
    differ only by those can be genuinely different legal entities.
    """
    if not value:
        return ""
    return " ".join(unicodedata.normalize("NFKC", value).split()).casefold()
