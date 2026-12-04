"""Company-name keys for matching the same employer across countries and sources.

"Google LLC", "Google UK Ltd", "Google Netherlands B.V." and "GOOGLE (UK) LIMITED" all key to
"google". The key strips accents, punctuation, parenthesised qualifiers, "trading as" tails, legal
forms for many jurisdictions, and trailing country/structure qualifiers ("UK", "Europe", "Group",
"Holdings").

A key only *proposes* a match. Whether a match is merged automatically or queued for review is
decided by `match_tier()`, because short or dictionary-word names ("Apple", "Oracle", "Arm",
"Wise") collide with unrelated small companies of the same name.
"""

import re
import unicodedata

# Legal forms, as tokens after punctuation removal and joining of single letters ("B.V." -> "bv").
LEGAL_FORMS = {
    "ltd", "limited", "plc", "llp", "lp", "llc", "inc", "incorporated", "corp", "corporation",
    "co", "company", "cic", "pllc", "pc",
    "bv", "nv", "vof", "cv",  # Netherlands / Belgium
    "aps", "as", "ivs", "amba",  # Denmark / Norway
    "gmbh", "ag", "kg", "ug", "ohg", "ev",  # DACH
    "sa", "sas", "sarl", "srl", "spa", "sl", "slu", "sau",  # FR / IT / ES / LU
    "ab", "oy", "oyj", "asa",  # Nordics
    "se", "kk", "pte", "pvt", "pty", "bhd", "sdn",
}
# Multi-word legal forms (matched as trailing token sequences).
LEGAL_PHRASES = [
    ("public", "limited", "company"),
    ("limited", "liability", "company"),
    ("limited", "liability", "partnership"),
    ("private", "limited"),
    ("co", "ltd"),
]
# Trailing country words that don't distinguish employers ("Google UK" == "Google"). Always
# stripped, except after "of"/"and"/... ("Bank of America", "Bank of Ireland").
COUNTRY_QUALIFIERS = {
    "uk", "gb", "england", "scotland", "wales", "britain", "ireland", "irl",
    "netherlands", "nederland", "holland", "nl", "denmark", "danmark", "dk",
    "usa", "us", "america",
}
QUALIFIER_PHRASES = [("united", "kingdom"), ("great", "britain"), ("north", "america")]
# Trailing structural words. Stripped only while at least two words remain, so
# "Goldman Sachs International" -> "goldman sachs" but "American International Group" stays
# "american international" and "Carrier Global" stays "carrier global".
STRUCTURAL_QUALIFIERS = {
    "europe", "european", "emea", "eu", "americas", "international", "intl", "global",
    "worldwide", "group", "holdings", "holding",
}

_PARENS = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_TRADING_AS = re.compile(r"\s(?:t/a|t\.a\.|trading as|d/b/a|dba)\s.*$")
_DOTCOM = re.compile(r"\.(?:com|co\.uk|io|ai|nl|dk)\b")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")
# Abbreviations used in government filing systems, expanded so spellings meet.
ABBREVIATIONS = {
    "svcs": "services", "svc": "service", "servs": "services", "mgmt": "management",
    "mgt": "management", "intl": "international", "natl": "national", "ctr": "center",
    "centre": "center", "techs": "technologies", "sys": "systems", "solns": "solutions",
    "assoc": "associates", "univ": "university", "labs": "laboratories", "lab": "laboratory",
}
_LETTER_AMP = re.compile(r"(?<=[a-z])&(?=[a-z])")


def _ascii_lower(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def _join_single_letters(tokens: list[str]) -> list[str]:
    """["b", "v"] -> ["bv"], ["i", "b", "m"] -> ["ibm"] (acronyms written with dots or spaces)."""
    out: list[str] = []
    run: list[str] = []
    for t in tokens:
        if len(t) == 1 and t.isalpha():
            run.append(t)
            continue
        if run:
            out.append("".join(run))
            run = []
        out.append(t)
    if run:
        out.append("".join(run))
    return out


# A qualifier right after one of these is part of the name: "Bank of America", "Bank of Ireland".
_KEEP_AFTER = {"of", "and", "the", "for", "de", "van", "von"}


def _strip_trailing(tokens: list[str]) -> list[str]:
    changed = True
    while changed and len(tokens) > 1:
        changed = False
        for phrase in LEGAL_PHRASES:
            n = len(phrase)
            if len(tokens) > n and tuple(tokens[-n:]) == phrase:
                tokens, changed = tokens[:-n], True
                break
        if changed:
            continue
        for phrase in QUALIFIER_PHRASES:
            n = len(phrase)
            if len(tokens) > n and tuple(tokens[-n:]) == phrase and tokens[-n - 1] not in _KEEP_AFTER:
                tokens, changed = tokens[:-n], True
                break
        if changed:
            continue
        last, before = tokens[-1], tokens[-2]
        if (
            last in LEGAL_FORMS
            or (last in COUNTRY_QUALIFIERS and before not in _KEEP_AFTER)
            or (last in STRUCTURAL_QUALIFIERS and len(tokens) > 2 and before not in _KEEP_AFTER)
        ):
            tokens, changed = tokens[:-1], True
    return tokens


def company_key(name: str | None) -> str:
    """Matching key for a company name. Empty string for empty input.

    >>> [company_key(n) for n in ["Google LLC", "Google UK Ltd", "Google Netherlands B.V."]]
    ['google', 'google', 'google']
    >>> company_key("The Goldman Sachs Group, Inc.")
    'goldman sachs'
    >>> company_key("International Business Machines Corp")
    'international business machines'
    >>> [company_key(n) for n in ["Bank of America, N.A.", "Bank of Ireland (UK) plc"]]
    ['bank of america na', 'bank of ireland']
    >>> [company_key(n) for n in ["American International Group", "S&P Global", "AT&T Inc."]]
    ['american international', 'sp global', 'att']
    """
    if not name:
        return ""
    s = _ascii_lower(name)
    s = _PARENS.sub(" ", s)
    s = _TRADING_AS.sub("", f" {s} ").strip()
    s = _DOTCOM.sub("", s)
    s = _LETTER_AMP.sub("", s)  # "s&p" -> "sp", "at&t" -> "att" (initialisms, not "X & Y")
    s = s.replace("&", " and ").replace("+", " and ")
    tokens = _NON_ALNUM.sub(" ", s).split()
    tokens = _join_single_letters(tokens)
    # Filing-system spellings: "AMAZON COM SERVICES" (= Amazon.com), "TATA CONSULTANCY SVCS".
    tokens = [ABBREVIATIONS.get(t, t) for t in tokens if t != "com" or len(tokens) == 1]
    if tokens and tokens[0] == "the" and len(tokens) > 1:
        tokens = tokens[1:]
    tokens = _strip_trailing(tokens)
    return " ".join(tokens)


# Big-company names that are also everyday words or common small-business names: an exact key
# match on these alone is not enough evidence to merge automatically.
AMBIGUOUS_SINGLE = {
    "amazon", "apple", "oracle", "target", "visa", "block", "meta", "match", "snap", "gap",
    "ball", "arm", "wise", "bolt", "sage", "shell", "next", "stripe", "notion", "discord",
    "ramp", "plaid", "snowflake", "zoom", "box", "elastic", "picnic", "square", "unity", "sky",
    "three", "miro", "slack", "chime", "intel", "spark", "atlas", "nova", "apex", "pioneer",
    "booking", "philips", "mollie", "epic", "canva", "lyft", "uber", "reddit", "brex", "wolt",
    "adobe", "sony", "zalando", "king", "toast", "affirm", "asana", "cohere", "samsara",
    "chime", "sinch", "contentful",
}

AUTO, REVIEW = "auto", "review"


def match_tier(key: str, trusted_single: bool = False) -> str:
    """How much an exact key match on `key` can be trusted.

    AUTO: multi-word keys ("goldman sachs", "bank of america"). A single word is AUTO only for a
    *trusted* company (the curated tech list, whose names are distinctive brands like "google"
    or "salesforce") and only if it has 5+ letters and is not in AMBIGUOUS_SINGLE. Everything
    else is REVIEW: S&P names that shrink to a common word ("Dover Corporation" -> "dover",
    "Carrier Global" -> "carrier"), short names ("ibm", "asml"), ambiguous brands ("apple").
    """
    if len(key.split()) >= 2:
        return AUTO
    if trusted_single and len(key) >= 5 and key not in AMBIGUOUS_SINGLE:
        return AUTO
    return REVIEW


# Words that make "<single-word company> + words" plausibly the same employer: "Amazon UK
# Services", "Microsoft Research", "Google Cloud", "Apple Retail". Without one of these, a
# prefix match on a single word ("Apple Butter Ltd", "AWS Accountants") is not even proposed.
CORPORATE_DESCRIPTORS = {
    "services", "service", "solutions", "technologies", "technology", "tech", "systems",
    "digital", "data", "software", "research", "development", "retail", "payments", "financial",
    "finance", "capital", "consulting", "operations", "cloud", "labs", "lab", "studios",
    "studio", "media", "networks", "network", "web", "marketplace", "engineering", "platforms",
    "platform", "innovation", "online", "securities", "investments", "bank", "markets",
    "logistics", "commerce", "ventures", "management", "computing", "electronics", "games",
}


def prefix_plausible(source_key: str, matched_key: str) -> bool:
    """Is source_key (= matched_key + extra words) worth proposing as the same employer?

    Structural words count too: "Apple Europe", "Google International" are classic subsidiaries.
    """
    if len(matched_key.split()) >= 2:
        return True
    extra = source_key[len(matched_key):].split()
    return any(t in CORPORATE_DESCRIPTORS or t in STRUCTURAL_QUALIFIERS for t in extra)
