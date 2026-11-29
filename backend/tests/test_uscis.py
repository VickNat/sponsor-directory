"""USCIS per-company volumes: discovery, capped per-name queries, signals. No network."""

import httpx
import pytest
from sqlalchemy import func, select

from app.entities import review
from app.entities.seeds import load_seeds
from app.models import (
    CanonicalCompany,
    MatchCandidate,
    ReviewStatus,
    SponsorshipSignal,
    USCISPetitioner,
    USCISPetitionerYear,
)
from app.us import uscis

ARCHIVE_2023 = """"Fiscal Year",Employer,"Initial Approval","Initial Denial","Continuing Approval","Continuing Denial",NAICS,"Tax ID",State,City,ZIP
2023,GOOGLE LLC,900,10,3000,20,54,3581,CA,MOUNTAIN VIEW,94043
2023,GOOGLE LLC,5,0,9,0,54,3581,NY,NEW YORK,10011
2023,AMAZON.COM SERVICES LLC,4000,50,6000,40,45,1234,WA,SEATTLE,98109
2023,APPLE INC,1500,5,2500,8,33,0001,CA,CUPERTINO,95014
2023,APPLE INC,1,0,0,0,33,0001,TX,AUSTIN,78701
2023,APPLE BLOSSOM CARE LLC,1,0,0,0,62,9999,NJ,NEWARK,07102
2023,ORACLE AMERICA INC,800,4,1200,3,51,7777,CA,REDWOOD CITY,94065
2023,SOME UNRELATED LLC,3,0,1,0,54,1111,IL,CHICAGO,60601
"""


def query_csv(name: str, fy: int, rows: list[tuple[str, str]]) -> str:
    out = ["Employer (Petitioner) Name,Fiscal Year   ,Industry (NAICS) Code,Measure Names,"
           "Petitioner City,Petitioner State,Petitioner Zip Code,Tax ID,Line by line,Measure Values"]
    for measure, value in rows:
        out.append(f'{name},{fy},,{measure},CITY,ST,00000,1234,1,"{value}"')
    return "\n".join(out) + "\n"


GOOGLE_2024 = [("New Employment Approval", "1,051"), ("New Employment Denial", "20"),
               ("Continuation Approval", "3,000"), ("Change of Employer Approval", "1,313"),
               ("Continuation Denial", "45")]


@pytest.fixture
def db(session_factory):
    with session_factory() as s:
        load_seeds(s)
        s.commit()
        yield s


@pytest.fixture
def archive_file(tmp_path):
    p = tmp_path / "h1b_datahubexport-2023.csv"
    p.write_text(ARCHIVE_2023)
    return p


def company_id(db, name):
    return db.scalar(select(CanonicalCompany.id).where(CanonicalCompany.canonical_name == name))


# -- parsing / safety ----------------------------------------------------------------------------


def test_query_url_keeps_the_trailing_spaces_in_the_year_field():
    url = uscis.query_url("GOOGLE LLC", 2024)
    assert "Fiscal%20Year%20%20%20=2024" in url
    assert "Employer%20%28Petitioner%29%20Name=GOOGLE%20LLC" in url


def test_parse_query_csv_sums_measures_with_thousands_separators():
    c = uscis.parse_query_csv(query_csv("GOOGLE LLC", 2024, GOOGLE_2024).splitlines(True), "GOOGLE LLC", 2024)
    assert (c.approvals_new, c.approvals_total, c.denials_total) == (1051, 5364, 65)
    assert c.measures["Change of Employer Approval"] == 1313


@pytest.mark.parametrize(("name", "fy"), [("GOOGLE INC", 2024), ("GOOGLE LLC", 2026)])
def test_parse_query_csv_rejects_ignored_filters(name, fy):
    text = query_csv("GOOGLE LLC", 2024, GOOGLE_2024)
    with pytest.raises(uscis.USCISError, match="filter not applied"):
        uscis.parse_query_csv(text.splitlines(True), name, fy)


def test_empty_result_is_zero_not_error():
    header_only = query_csv("X", 2024, []).splitlines(True)[:1]
    assert uscis.parse_query_csv(header_only, "X", 2024).approvals_total == 0


def test_oversized_response_is_aborted():
    big = query_csv("GOOGLE LLC", 2024, GOOGLE_2024) + "x" * (uscis.QUERY_MAX_BYTES + 10)
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=big)))
    with pytest.raises(uscis.USCISError, match="exceeded"):
        uscis.fetch_year(client, "GOOGLE LLC", 2024)


def test_archive_403_explains_the_browser_route():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(403)))
    with pytest.raises(uscis.USCISError, match="download in a browser"):
        list(uscis.stream_archive(client, 2023))


# -- discovery -----------------------------------------------------------------------------------


def test_discover_from_local_file(db, archive_file):
    r = uscis.discover(db, files=[archive_file])
    db.commit()
    assert r.rows == 8 and r.distinct_names == 6  # GOOGLE LLC and APPLE INC appear twice
    got = {p.name: (p.company_id, p.method, p.state) for p in db.scalars(select(USCISPetitioner))}
    assert got["GOOGLE LLC"] == (company_id(db, "Google"), "exact", "CA")  # most common place
    assert got["AMAZON.COM SERVICES LLC"][0] == company_id(db, "Amazon")  # alias "Amazon Services"
    assert got["APPLE INC"][:2] == (company_id(db, "Apple"), "exact+state")  # ambiguous, but CA = HQ
    assert "APPLE BLOSSOM CARE LLC" not in got and "SOME UNRELATED LLC" not in got
    # Oracle's HQ is TX, the petitioner files from CA: not corroborated -> review.
    assert "ORACLE AMERICA INC" not in got
    assert any(mc.source_name == "ORACLE AMERICA INC" for mc, _ in review.pending(db, "us_uscis"))


def test_discover_is_idempotent_and_honours_review(db, archive_file):
    uscis.discover(db, files=[archive_file])
    db.commit()
    before = db.scalar(select(func.count()).select_from(USCISPetitioner))
    [mc] = [mc for mc, _ in review.pending(db, "us_uscis") if mc.source_name == "ORACLE AMERICA INC"]
    review.decide(db, [mc.id], ReviewStatus.approved)
    db.commit()

    r = uscis.discover(db, files=[archive_file])
    db.commit()
    assert r.new_petitioners == 1  # only the approved Oracle name is new
    oracle = db.scalars(select(USCISPetitioner).where(USCISPetitioner.name == "ORACLE AMERICA INC")).one()
    assert (oracle.company_id, oracle.method) == (company_id(db, "Oracle"), "approved")
    assert db.scalar(select(func.count()).select_from(USCISPetitioner)) == before + 1


# -- fetch + signals -----------------------------------------------------------------------------


def hub(pages: dict[tuple[str, int], list[tuple[str, str]]], calls: list):
    def handler(request: httpx.Request) -> httpx.Response:
        from urllib.parse import parse_qs, urlsplit

        q = parse_qs(urlsplit(str(request.url)).query)
        name, fy = q["Employer (Petitioner) Name"][0], int(q["Fiscal Year   "][0])
        calls.append((name, fy))
        if (name, fy) == ("AMAZON.COM SERVICES LLC", 2025):
            return httpx.Response(500)
        return httpx.Response(200, text=query_csv(name, fy, pages.get((name, fy), [])))
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fetch_is_resumable_and_signals_sum_petitioners(db, archive_file):
    uscis.discover(db, files=[archive_file])
    db.commit()
    pages = {("GOOGLE LLC", 2024): GOOGLE_2024,
             ("AMAZON.COM SERVICES LLC", 2024): [("New Employment Approval", "347"), ("Continuation Approval", "989")]}
    calls: list = []
    r = uscis.fetch(db, [2024, 2025], client=hub(pages, calls), pause=0)
    n_pet = db.scalar(select(func.count()).select_from(USCISPetitioner))
    assert r.planned == n_pet * 2 and r.failed == 1 and r.fetched == n_pet * 2 - 1
    assert "AMAZON.COM SERVICES LLC FY2025" in r.errors[0]

    calls.clear()
    r2 = uscis.fetch(db, [2024, 2025], client=hub(pages, calls), pause=0)
    assert calls == [("AMAZON.COM SERVICES LLC", 2025)]  # only the failed pair is retried
    calls.clear()
    uscis.fetch(db, [2024, 2025], client=hub(pages, calls), pause=0, refetch_years=[2025])
    assert {fy for _, fy in calls} == {2025}  # latest year re-queried, history not

    n = uscis.rebuild_us_signals(db)
    db.commit()
    assert n == db.scalar(select(func.count()).select_from(USCISPetitionerYear))  # 1 petitioner/company here
    g = db.scalars(select(SponsorshipSignal).where(
        SponsorshipSignal.company_id == company_id(db, "Google"), SponsorshipSignal.year == 2024)).one()
    assert (g.source, g.country, g.approvals_new, g.approvals_total, g.denials_total, g.can_sponsor) == \
        ("us_uscis", "US", 1051, 5364, 65, True)
    assert g.details == {"petitioners": ["GOOGLE LLC"]}
    g25 = db.scalars(select(SponsorshipSignal).where(
        SponsorshipSignal.company_id == company_id(db, "Google"), SponsorshipSignal.year == 2025)).one()
    assert g25.can_sponsor is False and g25.approvals_total == 0
    assert db.scalar(select(func.count()).select_from(MatchCandidate).where(MatchCandidate.source == "us_uscis")) >= 1
