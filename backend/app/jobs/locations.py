"""Which of our countries (GB, NL, DK, US) a free-text job location is in.

Boards write locations every way: "London, UK", "Seattle, San Francisco, New York City",
"Remote - US", "Amsterdam, Netherlands; Berlin, Germany", "Cambridge, MA". We only need to know
whether a role is in one of our four countries, so this matches country names, major cities and US
state codes, and is careful with the city names that exist in two places (Cambridge, Birmingham,
London in Ontario, Manchester in New Hampshire). A location we can't place yields no country, and
the role is skipped rather than guessed.
"""

import re

ORDER = ("GB", "NL", "DK", "US")

# Country names as ATSs spell them in structured fields (Ashby's addressCountry, etc.).
COUNTRY_NAMES = {
    "united kingdom": "GB", "uk": "GB", "great britain": "GB", "england": "GB", "scotland": "GB",
    "wales": "GB", "northern ireland": "GB", "gb": "GB",
    "netherlands": "NL", "the netherlands": "NL", "nl": "NL", "holland": "NL",
    "denmark": "DK", "dk": "DK",
    "united states": "US", "united states of america": "US", "usa": "US", "us": "US",
}

_US_STATES = (  # not "georgia": it is also a country ("Tbilisi, Georgia"); ", GA" and Atlanta cover it
    "alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|"
    "hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|"
    "michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|"
    "new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|"
    "rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|"
    "west virginia|wisconsin|wyoming"
)
# Two-letter codes after a comma ("Austin, TX"). Excludes codes that are also common elsewhere
# in job locations: "CA" alone could be Canada, so it needs a US-looking city or no "canada".
_US_CODES = (
    "AL|AK|AZ|AR|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|"
    "NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY"
)
_US_CITIES = (
    "san francisco|new york|nyc|seattle|austin|boston|chicago|los angeles|denver|atlanta|miami|"
    "palo alto|mountain view|menlo park|sunnyvale|san jose|redwood city|san mateo|bellevue|redmond|"
    "portland|pittsburgh|philadelphia|dallas|houston|raleigh|salt lake city|phoenix|minneapolis|"
    "detroit|san diego|irvine|nashville|washington,? d\\.?c\\.?|hawthorne|starbase|cape canaveral|"
    "mcgregor|brooklyn|jersey city|santa clara|cupertino|oakland|berkeley|boulder|lehi|"
    "research triangle|silicon valley|bay area|sf bay"
)

_RULES: list[tuple[str, re.Pattern]] = [
    ("GB", re.compile(
        r"\b(united kingdom|great britain|england|scotland|(?<!new south )wales|northern ireland|u\.k\.|uk|"
        r"london(?!,\s*(on|ontario|canada|ky|kentucky)\b)|manchester(?!,\s*(nh|new hampshire)\b)|"
        r"edinburgh|glasgow|bristol|leeds|oxford(?!,\s*(ms|oh|mississippi|ohio)\b)|"
        r"cambridge(?!,\s*(ma|massachusetts|on|ontario)\b)|birmingham(?!,\s*(al|alabama)\b)|belfast|cardiff|"
        r"brighton|newcastle|sheffield|nottingham|liverpool|reading,\s*(uk|england|berkshire)|"
        r"milton keynes|guildford|bath,\s*(uk|england))\b", re.I)),
    ("NL", re.compile(
        r"\b(the netherlands|netherlands|nederland|holland|amsterdam|rotterdam|utrecht|eindhoven|"
        r"the hague|den haag|delft|leiden|groningen|haarlem|hilversum)\b", re.I)),
    ("DK", re.compile(r"\b(denmark|danmark|copenhagen|k[øo]benhavn|aarhus|odense|aalborg)\b", re.I)),
    ("US", re.compile(
        rf"\b(united states|u\.s\.a?\.?|usa|us|{_US_STATES}|{_US_CITIES}|"
        r"cambridge,\s*(ma|massachusetts)|birmingham,\s*(al|alabama)|manchester,\s*(nh|new hampshire))\b",
        re.I)),
    ("US", re.compile(rf",\s*({_US_CODES})\b")),  # "Austin, TX" (case-sensitive: codes are caps)
    ("US", re.compile(r",\s*CA\b(?![^;|]*(?i:canada))")),  # "Irvine, CA" but not "Toronto, CA, Canada"
]
# "US" as a bare word is too common in English ("Join us"), but locations are short and don't use
# it that way; "Remote - US", "US-Remote" and "New York, US" are what we see.


# A part of a location that names another country ("Sydney, New South Wales, Australia",
# "Newcastle, Australia", "London, Ontario, Canada") is about that country, whatever city names it
# shares with ours, unless it also names one of ours ("Remote, United Kingdom").
_FOREIGN = re.compile(
    r"\b(australia|new zealand|canada|india|(?<!northern )ireland|germany|france|spain|portugal|italy|"
    r"belgium|switzerland|austria|sweden|norway|finland|poland|czechia|czech republic|romania|greece|"
    r"hungary|bulgaria|croatia|serbia|ukraine|estonia|latvia|lithuania|singapore|japan|china|hong kong|"
    r"taiwan|korea|philippines|indonesia|vietnam|thailand|malaysia|israel|united arab emirates|uae|"
    r"saudi arabia|egypt|nigeria|kenya|south africa|brazil|mexico|argentina|colombia|chile|peru|"
    r"pakistan|bangladesh|turkey|t[üu]rkiye)\b", re.I)
_OURS_BY_NAME = re.compile(
    r"\b(united kingdom|great britain|england|scotland|(?<!new south )wales|northern ireland|uk|u\.k\.|"
    r"netherlands|holland|nederland|denmark|danmark|united states|usa|us|u\.s\.a?\.?)\b", re.I)


def countries_in(text: str | None) -> set[str]:
    """Our countries mentioned in a free-text location, read one part at a time."""
    if not text:
        return set()
    found: set[str] = set()
    for part in re.split(r"[;|/]|\bor\b", text):
        if _FOREIGN.search(part) and not _OURS_BY_NAME.search(part):
            continue
        found |= {cc for cc, rx in _RULES if rx.search(part)}
    return found


def country_from_name(name: str | None) -> str | None:
    """ISO code for a country name or code from a structured field ("United Kingdom", "GB")."""
    return COUNTRY_NAMES.get((name or "").strip().lower()) or (
        name.strip().upper() if name and name.strip().upper() in ORDER else None
    )


def ordered(codes: set[str]) -> str:
    return ",".join(c for c in ORDER if c in codes)
