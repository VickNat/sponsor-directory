"""What a job posting says about visa sponsorship and relocation.

We read the posting's own words, nothing else: "visa sponsorship is available" -> offered, "we are
unable to sponsor visas" / "you must already have the right to work" -> not_offered, both ->
unclear (often "we sponsor in the UK but not the US"). A posting that says nothing gets None:
silence is the common case and means "ask", not "no". The sentence that decided it is kept, so the
site can quote it instead of asking people to trust a badge.

Patterns are deliberately literal. A missed mention costs little (the company's register status is
still shown); a wrong "sponsorship offered" would send someone after a role that can't take them.
"""

import html
import re

OFFERED, NOT_OFFERED, UNCLEAR = "offered", "not_offered", "unclear"
NOTE_MAX = 300

_TAG = re.compile(r"<[^>]+>")
_BLOCK = re.compile(r"</?(p|div|li|ul|ol|br|h[1-6]|tr|section)\b[^>]*>", re.I)
_SPACE = re.compile(r"[ \t\r\f\v ]+")


def html_to_text(markup: str | None) -> str:
    """Plain text from (possibly entity-escaped) HTML, with block elements on their own lines."""
    if not markup:
        return ""
    s = html.unescape(markup)
    if "&lt;" in s or "&gt;" in s:  # Greenhouse escapes its HTML once more
        s = html.unescape(s)
    s = _BLOCK.sub("\n", s)
    s = html.unescape(_TAG.sub(" ", s))
    lines = (_SPACE.sub(" ", line).strip() for line in s.split("\n"))
    return "\n".join(line for line in lines if line)


_SPONSOR = r"(visa\s+|h-?1b\s+)?sponsor(ship|ing|ed)?"
_QUALIFIED = r"(visa|employer|employment|immigration|work\s+visa|h-?1b)\s+sponsor(ship)?"  # not "export licence sponsorship"
_NEGATIVE = re.compile(
    r"(\b(unable|not able|cannot|can ?not|can't|won't|will not|do not|does not|don't|doesn't|are not|is not|"
    r"aren't|isn't|not in a position)\s+(to\s+)?(currently\s+)?(offer|provide|support|consider)?\s*(any\s+)?"
    rf"(employment\s+|work\s+|immigration\s+|future\s+|new\s+)?{_SPONSOR}"
    r"|\b(unable|not able|cannot|can't|do not|does not|will not|won't)\s+(to\s+)?(support|sponsor|assist\s+with)\s+"
    r"(any\s+)?(visa|work\s+permit|immigration)\s+applications?"
    r"|\bnot\b[^!?\n]{0,200}\b(support|offer|provide)\s+(future\s+|new\s+)?(f-1\s+or\s+)?(h-?1b|visa|immigration)\s+sponsorship"
    r"|\bno\s+(visa\s+|immigration\s+)?sponsorship"
    r"|\bsponsorship\b[^.!?\n]{0,40}\b(is|are|will\s+be)\s+(unavailable|not\s+(available|offered|provided|possible|supported))"
    r"|\bsponsorship\s+(is\s+|will\s+)?(not|unavailable|n't)\b"
    r"|\bwithout\s+(the\s+)?(need\s+(for|of)\s+)?(current\s+or\s+future\s+|future\s+|any\s+|new\s+)?"
    rf"({_QUALIFIED}|sponsor(ship)?\s+(now\s+or\s+in\s+the\s+future|in\s+the\s+future))"
    r"|\bnot\s+(be\s+)?eligible\s+for\s+(visa\s+)?sponsorship"
    r"|\bmust\s+(already\s+)?(have|hold|possess)\s+(the\s+|a\s+|an\s+|full\s+|valid\s+|existing\s+)*"
    r"(right|authori[sz]ation|eligibility|permission)\s+to\s+work"
    r"|\b(existing|valid\s+and\s+current|valid|current|full)\s+right\s+to\s+work\b"
    # US-persons-only roles (ITAR/export rules, government work) can't be sponsored at all.
    r"|\bmust\s+be\s+(a\s+)?(\(i\)\s+)?u\.?s\.?\s+(citizen|person|national)"
    r"|\bu\.?s\.?\s+person\s+status"
    r"|\bu\.?s\.?\s+citizenship\s+(is\s+)?required"
    r"|\btop\s+secret\s+(security\s+)?clearance"
    r"|\b(active|obtain|hold)\b[^.!?\n]{0,40}\bu\.?s\.?\s+(government\s+)?security\s+clearance)",
    re.I,
)
_POSITIVE = re.compile(
    rf"(\b{_SPONSOR}\s+(is\s+|may\s+be\s+|can\s+be\s+|will\s+be\s+)?(available|offered|provided|possible|supported)"
    rf"|\b(we|they|company)\s+(can|will|do|are able to|may)\s+(offer\s+|provide\s+|support\s+)?{_SPONSOR}"
    r"|\b(offer|offers|offering|provide|provides|providing|including|includes)\s+(full\s+)?(visa|immigration)\s+"
    r"(sponsorship|support|assistance)"
    r"|\b(visa|immigration)\s+(sponsorship\s+)?(and|&)\s+relocation\s+(support|assistance|package)"
    r"|\brelocation\s+(support|assistance)?\s*(and|&)\s+(visa|immigration)\s+(support|assistance|sponsorship)"
    r"|\bvisa\s+sponsorship\s+(where|when|if)\s+(applicable|possible|needed|required|eligible)"
    rf"|\bopen\s+to\s+{_SPONSOR}"
    r"|\bskilled\s+worker\s+(visa\s+)?sponsorship\s+(is\s+)?available)",
    re.I,
)
# Application-form questions that mention sponsorship without answering it.
_QUESTION = re.compile(r"(require|need)\s+(visa\s+|employment\s+)?sponsorship\b[^.?!\n]*\?", re.I)
_RELOCATION = re.compile(
    r"\b(relocation\s+(support|assistance|package|bonus|allowance|stipend|benefits?)|"
    r"(support|assistance|help)\s+(with|for)\s+(your\s+)?relocation|relocation\s+is\s+(available|offered|provided)|"
    r"we\s+(will\s+|can\s+)?(help\s+you\s+)?relocate|relocation\s+(and|&)\s+(visa|immigration))\b",
    re.I,
)
# "This position is not eligible for relocation assistance" mentions relocation but offers none.
_NEGATED = re.compile(r"\b(not|no|unable|ineligible|cannot|without)\b|n't\b", re.I)
_THIS_ROLE = re.compile(r"\bth(is|e)\s+(role|position|job|internship|opening|vacancy)\b", re.I)
_SENTENCE = re.compile(r"[^.!?\n]*(?:[.!?]|$)")
# Abbreviations whose dots aren't sentence ends ("certain U.S. visa categories").
_ABBREV = re.compile(r"\b(U\.S\.A?|U\.K\.|e\.g\.|i\.e\.|etc\.|Inc\.|Ltd\.|No\.)", re.I)


def _sentences(text: str) -> list[str]:
    text = _ABBREV.sub(lambda m: m.group(0).replace(".", "․"), text)  # one-dot leader, restored below
    return [s.strip().replace("․", ".") for line in text.split("\n")
            for s in _SENTENCE.findall(line) if s.strip()]


def classify(text: str) -> tuple[str | None, str | None, bool]:
    """(sponsorship verdict, the sentence behind it, relocation support mentioned)."""
    neg = pos = None
    for s in _sentences(text):
        if _QUESTION.search(s):
            continue
        if _NEGATIVE.search(s):  # a negative sentence never counts as positive ("unable to provide visa sponsorship")
            neg = neg or s
        elif _POSITIVE.search(s):
            pos = pos or s
    relocation = any(_RELOCATION.search(s) and not _NEGATED.search(s) for s in _sentences(text))
    if neg and pos:
        # A line about this specific role beats a company-wide perk list ("visa sponsorship where
        # applicable" ... "we're unable to offer visa sponsorship for this role").
        neg_here, pos_here = bool(_THIS_ROLE.search(neg)), bool(_THIS_ROLE.search(pos))
        if neg_here != pos_here:
            return (NOT_OFFERED, _note(neg), relocation) if neg_here else (OFFERED, _note(pos), relocation)
        return UNCLEAR, _note(f"{pos} … {neg}"), relocation
    if neg:
        return NOT_OFFERED, _note(neg), relocation
    if pos:
        return OFFERED, _note(pos), relocation
    return None, None, relocation


def _note(s: str) -> str:
    s = " ".join(s.split())
    return s if len(s) <= NOTE_MAX else s[: NOTE_MAX - 1].rstrip() + "…"
