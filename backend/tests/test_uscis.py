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
    USCISTaxID,
)
from app.entities.resolver import Resolver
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


def test_query_url_escapes_commas_so_tableau_reads_one_name():
    url = uscis.query_url("CAPGEMINI AMERICA, INC.", 2025)
    assert url.endswith("Name=CAPGEMINI%20AMERICA%5C%2C%20INC.")
    from urllib.parse import parse_qs, urlsplit

    raw = parse_qs(urlsplit(url).query)["Employer (Petitioner) Name"][0]
    assert tableau_values(raw) == ["CAPGEMINI AMERICA, INC."]
    assert tableau_values("CAPGEMINI AMERICA, INC.") == ["CAPGEMINI AMERICA", " INC."]  # the old bug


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


def tax_ids(db) -> dict[tuple[int, str], int]:
    return {(t.company_id, t.tax_id): t.approvals for t in db.scalars(select(USCISTaxID))}


def test_archive_rows_carry_the_tax_id(archive_file, tmp_path):
    rows = list(uscis.read_archive_file(archive_file))
    assert {(r.name, r.tax_id) for r in rows if r.name.startswith(("GOOGLE", "APPLE INC"))} == {
        ("GOOGLE LLC", "3581"), ("APPLE INC", "0001")}  # leading zero kept
    unquoted = tmp_path / "h1b_datahubexport-2021.csv"  # FY2020-2021 style: numbers unquoted
    unquoted.write_text(ARCHIVE_2023.splitlines()[0] + "\n2021,INFOSYS LIMITED,9,0,9,0,54,235,TX,X,1\n"
                        "2021,NO TAX ID LLC,1,0,0,0,54,,TX,X,1\n")
    assert [r.tax_id for r in uscis.read_archive_file(unquoted)] == ["0235", None]


def test_discover_accepts_a_doubtful_name_under_the_companys_own_tax_id(db, tmp_path):
    header = ARCHIVE_2023.splitlines()[0] + "\n"
    first = tmp_path / "h1b_datahubexport-2023.csv"
    first.write_text(header + "2023,JPMORGAN CHASE CO,300,2,500,1,52,4428,IL,CHICAGO,60603\n")
    uscis.discover(db, files=[first])  # learns JPMorgan's Tax ID 4428, filing from IL
    db.commit()
    older = tmp_path / "h1b_datahubexport-2019.csv"
    older.write_text(header +
                     "2019,JPMORGAN CHASE & CO,250,0,400,0,52,4428,IL,CHICAGO,60603\n"  # own Tax ID + state
                     "2019,JPMORGAN CHASE AND CO,5,0,0,0,52,4428,TX,PLANO,75024\n"     # own Tax ID, other state
                     "2019,JPMORGAN CHASE & CO.,5,0,0,0,52,1111,IL,CHICAGO,60603\n")    # other Tax ID
    jpm = company_id(db, "JPMorgan Chase")
    resolver = Resolver.from_db(db)
    for name in ("JPMORGAN CHASE & CO", "JPMORGAN CHASE AND CO", "JPMORGAN CHASE & CO."):
        assert [(c.company_id, c.tier) for c in resolver.match_name(name)] == [(jpm, "review")], name
    r = uscis.discover(db, files=[older])
    db.commit()
    got = {p.name: (p.company_id, p.method) for p in db.scalars(select(USCISPetitioner))}
    assert got["JPMORGAN CHASE & CO"] == (jpm, "taxid+state") and r.accepted["taxid+state"] == 1
    assert "JPMORGAN CHASE AND CO" not in got and "JPMORGAN CHASE & CO." not in got
    pending = {mc.source_name for mc, _ in review.pending(db, "us_uscis")}
    assert {"JPMORGAN CHASE AND CO", "JPMORGAN CHASE & CO."} <= pending
    assert "JPMORGAN CHASE & CO" not in pending


def test_discover_stores_tax_ids_of_known_names_idempotently(db, archive_file):
    r = uscis.discover(db, files=[archive_file])
    db.commit()
    assert tax_ids(db) == {
        (company_id(db, "Google"), "3581"): 3914,  # initial + continuing, both rows
        (company_id(db, "Amazon"), "1234"): 10000,
        (company_id(db, "Apple"), "0001"): 4001,
    }  # not Apple Blossom Care's or the unrelated LLC's: those names aren't ours
    assert r.tax_ids == 3
    again = uscis.discover(db, files=[archive_file])
    db.commit()
    assert again.tax_ids == 0 and len(tax_ids(db)) == 3


def test_probe_targets_take_big_tax_ids_and_each_companys_biggest(db):
    google, meta = company_id(db, "Google"), company_id(db, "Meta")
    db.add_all([
        USCISTaxID(company_id=google, tax_id="3581", approvals=3914, discovered_from="t"),
        USCISTaxID(company_id=google, tax_id="9999", approvals=2, discovered_from="t"),  # a typo
        USCISTaxID(company_id=meta, tax_id="4242", approvals=3, discovered_from="t"),  # small filer
    ])
    db.flush()
    assert uscis.probe_targets(db) == {"3581": {google}, "4242": {meta}}


def taxid_csv(fy: int, rows: list[tuple[str, str, str, int]]) -> str:
    out = ["Employer (Petitioner) Name,Fiscal Year   ,Industry (NAICS) Code,Measure Names,"
           "Petitioner City,Petitioner State,Petitioner Zip Code,Tax ID,Line by line,Measure Values"]
    for name, state, tax, decisions in rows:
        out.append(f'"{name}",{fy},,New Employment Approval,CITY,{state},00000,{tax},1,"{decisions:,}"')
    return "\n".join(out) + "\n"


def taxid_hub(pages: dict[tuple[str, int], list[tuple[str, str, str, int]]], calls: list):
    def handler(request: httpx.Request) -> httpx.Response:
        from urllib.parse import parse_qs, urlsplit

        q = parse_qs(urlsplit(str(request.url)).query)
        tax, fy = q["Tax ID"][0], int(q["Fiscal Year   "][0])
        calls.append((tax, fy))
        return httpx.Response(200, text=taxid_csv(fy, pages.get((tax, fy), [])))
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_probe_finds_respelled_names_through_tax_ids(db, archive_file):
    uscis.discover(db, files=[archive_file])
    jpm = company_id(db, "JPMorgan Chase")
    db.add(USCISPetitioner(company_id=jpm, name="JPMORGAN CHASE CO", state="IL", method="exact",
                           discovered_from="t"))
    db.add(USCISTaxID(company_id=jpm, tax_id="4428", approvals=500, discovered_from="t"))
    db.commit()
    pages = {
        ("3581", 2025): [("GOOGLE LLC", "CA", "3581", 100),     # known already
                         ("GOOGLE, LLC", "CA", "3581", 12),     # respelled: AUTO -> accepted
                         ("SOME BAKERY INC", "NY", "3581", 3),  # shares the 4 digits: ignored
                         ("GOOGLE INC", "CA", "3581", 0)],      # no decisions: ignored
        ("4428", 2025): [("JPMORGAN CHASE & CO", "IL", "4428", 400),   # review tier, same state
                         ("JPMORGAN CHASE AND CO", "TX", "4428", 7)],  # review tier, other state
        ("1234", 2025): [("AMAZON COM SERVICES LLC", "WA", "9999", 5)],  # filter ignored
    }
    calls: list = []
    r = uscis.probe(db, [2025], client=taxid_hub(pages, calls), pause=0)
    db.commit()
    assert (r.tax_ids, r.queries, r.failed) == (4, 4, 1)
    assert sorted(calls) == [("0001", 2025), ("1234", 2025), ("3581", 2025), ("4428", 2025)]
    assert "Tax ID 1234 FY2025" in r.errors[0] and "filter not applied" in r.errors[0]
    assert dict(r.accepted) == {"taxid": 1, "taxid+state": 1}
    got = {p.name: (p.company_id, p.method, p.state, p.discovered_from)
           for p in db.scalars(select(USCISPetitioner))}
    assert got["GOOGLE, LLC"] == (company_id(db, "Google"), "taxid", "CA", "hub Tax ID FY2025")
    assert got["JPMORGAN CHASE & CO"][:3] == (jpm, "taxid+state", "IL")
    assert "SOME BAKERY INC" not in got and "GOOGLE INC" not in got
    pending = {mc.source_name for mc, _ in review.pending(db, "us_uscis")}
    assert "JPMORGAN CHASE AND CO" in pending and "SOME BAKERY INC" not in pending

    again = uscis.probe(db, [2025], client=taxid_hub(pages, []), pause=0)
    db.commit()
    assert sum(again.accepted.values()) == 0 and again.review_queued == 0  # stable on re-runs

    # The new names are ordinary petitioners now: fetch picks them up for every year.
    fetched: list = []
    uscis.fetch(db, [2024], client=hub({}, fetched), pause=0)
    assert {"GOOGLE, LLC", "JPMORGAN CHASE & CO"} <= {name for name, _ in fetched}


# -- fetch + signals -----------------------------------------------------------------------------


def tableau_values(raw: str) -> list[str]:
    """Like Tableau: a filter value splits on unescaped commas; a backslash makes the next char literal."""
    out, cur, chars = [], "", iter(raw)
    for ch in chars:
        if ch == "\\":
            cur += next(chars, "")
        elif ch == ",":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def hub(pages: dict[tuple[str, int], list[tuple[str, str]]], calls: list):
    def handler(request: httpx.Request) -> httpx.Response:
        from urllib.parse import parse_qs, urlsplit

        q = parse_qs(urlsplit(str(request.url)).query)
        names, fy = tableau_values(q["Employer (Petitioner) Name"][0]), int(q["Fiscal Year   "][0])
        if len(names) > 1:  # an unescaped comma: none of the pieces is a real name
            return httpx.Response(200, text=query_csv("X", fy, []).splitlines(True)[0])
        name = names[0]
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


# -- scheduled refresh ---------------------------------------------------------------------------


def test_fiscal_year_starts_in_october():
    from datetime import date

    assert uscis.fiscal_year(date(2026, 9, 30)) == 2026
    assert uscis.fiscal_year(date(2026, 10, 1)) == 2027


def test_refresh_requeries_recent_years_and_skips_an_unpublished_one(db, archive_file):
    from datetime import date

    uscis.discover(db, files=[archive_file])
    db.commit()
    pages = {("GOOGLE LLC", 2024): GOOGLE_2024,
             ("GOOGLE LLC", 2025): [("New Employment Approval", "900")],
             ("AMAZON.COM SERVICES LLC", 2024): [("New Employment Approval", "347")]}
    calls: list = []
    uscis.fetch(db, [2024], client=hub(pages, calls), pause=0)  # history, as production has it
    calls.clear()

    # 1 Nov 2025 is in FY2026, which the hub hasn't published: only FY2025 is re-queried.
    r = uscis.refresh_recent(db, today=date(2025, 11, 1), client=hub(pages, calls), pause=0)
    n_pet = db.scalar(select(func.count()).select_from(USCISPetitioner))
    assert (r.years, r.unpublished) == ([2025], [2026])
    assert [c for c in calls if c[1] == 2026][0] == ("GOOGLE LLC", 2026)  # biggest filer asked first
    assert len([c for c in calls if c[1] == 2026]) <= 3  # a sample, never the whole list
    assert r.fetch.planned == n_pet and r.fetch.failed == 1  # the hub's 500 for Amazon FY2025
    assert not db.scalar(select(func.count()).select_from(USCISPetitionerYear)
                         .where(USCISPetitionerYear.fiscal_year == 2026))  # no zeros stored
    g25 = db.scalars(select(SponsorshipSignal).where(
        SponsorshipSignal.company_id == company_id(db, "Google"), SponsorshipSignal.year == 2025)).one()
    assert g25.approvals_new == 900 and r.signals > 0


def test_refresh_fails_when_the_hub_refuses(db, archive_file):
    from datetime import date

    uscis.discover(db, files=[archive_file])
    db.commit()
    refusing = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(403)))
    with pytest.raises(uscis.USCISError, match="HTTP 403"):
        uscis.refresh_recent(db, today=date(2025, 11, 1), client=refusing, pause=0)
