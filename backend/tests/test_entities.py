"""v2 entity resolution: name keys, match tiers, resolver, seed loading, review queue."""

import pytest
from sqlalchemy import func, select

from app.entities import review
from app.entities.normalize import AUTO, REVIEW, company_key, match_tier, prefix_plausible
from app.entities.resolver import Resolver
from app.entities.seeds import hq_country, load_seeds, merge_seeds, read_sp500, read_tech
from app.models import (
    CanonicalCompany,
    CompanyAlias,
    CompanyList,
    MatchCandidate,
    ReviewStatus,
    SponsorshipSignal,
)

# -- keys ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Google LLC", "google"),
        ("Google UK Ltd", "google"),
        ("Google Netherlands B.V.", "google"),
        ("GOOGLE (UK) LIMITED", "google"),
        ("Alphabet Inc. (Class A)", "alphabet"),
        ("Amazon.com, Inc.", "amazon"),
        ("Amazon Web Services EMEA SARL", "amazon web services"),
        ("Meta Platforms, Inc.", "meta platforms"),
        ("The Goldman Sachs Group, Inc.", "goldman sachs"),
        ("Goldman Sachs International", "goldman sachs"),
        ("International Business Machines Corporation", "international business machines"),
        ("I.B.M. United Kingdom Limited", "ibm"),
        ("Bank of America, N.A.", "bank of america na"),
        ("Bank of Ireland (UK) plc", "bank of ireland"),
        ("American International Group", "american international"),
        ("Carrier Global", "carrier global"),
        ("S&P Global", "sp global"),
        ("AT&T Inc.", "att"),
        ("Ernst & Young LLP", "ernst and young"),
        ("Novo Nordisk A/S", "novo nordisk"),
        ("SAP SE", "sap"),
        ("Siemens AG", "siemens"),
        ("Booking.com B.V.", "booking"),
        ("BRANOS OXFORD LTD T/A LILO", "branos oxford"),
        ("Société Générale S.A.", "societe generale"),
        ("", ""),
    ],
)
def test_company_key(name, key):
    assert company_key(name) == key


def test_match_tiers():
    assert match_tier("goldman sachs") == AUTO  # multi-word
    assert match_tier("google", trusted_single=True) == AUTO  # curated, distinctive
    assert match_tier("dover") == REVIEW  # S&P name that shrank to a common word
    assert match_tier("apple", trusted_single=True) == REVIEW  # ambiguous even if curated
    assert match_tier("ibm", trusted_single=True) == REVIEW  # too short


def test_prefix_plausibility():
    assert prefix_plausible("amazon uk services", "amazon")
    assert prefix_plausible("microsoft research", "microsoft")
    assert not prefix_plausible("apple butter", "apple")
    assert not prefix_plausible("aws accountants", "aws")
    assert prefix_plausible("goldman sachs svc", "goldman sachs")  # multi-word match: anything


def test_hq_country():
    assert hq_country("Saint Paul, Minnesota") == "US"
    assert hq_country("Washington, D.C.") == "US"
    assert hq_country("Dublin, Ireland") == "IE"
    assert hq_country("none") is None


# -- resolver ------------------------------------------------------------------------------------


@pytest.fixture
def resolver():
    entries = [
        (1, {"google", "alphabet"}),
        (2, {"apple"}),
        (3, {"dover"}),
        (4, {"goldman sachs"}),
        (5, {"amazon", "amazon web services"}),
        (6, {"acme"}),
        (7, {"acme"}),  # two companies share a key
    ]
    return Resolver(entries, trusted={1, 2, 5})


def test_exact_matches_and_tiers(resolver):
    [c] = resolver.match_name("Google UK Limited")
    assert (c.company_id, c.method, c.tier) == (1, "exact", AUTO)
    assert resolver.match_name("Alphabet Inc.")[0].company_id == 1
    assert resolver.match_name("Apple (UK) Limited")[0].tier == REVIEW  # ambiguous brand
    assert resolver.match_name("Dover Ltd")[0].tier == REVIEW  # untrusted single word
    assert resolver.match_name("Goldman Sachs International")[0].tier == AUTO
    assert {c.tier for c in resolver.match_name("Acme Ltd")} == {REVIEW}  # shared key


def test_prefix_and_fuzzy(resolver):
    [c] = resolver.match_name("Amazon UK Services Ltd")
    assert (c.company_id, c.method, c.tier) == (5, "prefix", REVIEW)
    assert resolver.match_name("Apple Butter Limited") == []  # no corporate descriptor
    [c] = resolver.match_name("Goldman Sachs Asset Management International")
    assert c.method == "prefix"
    [c] = resolver.match_name("Goldmann Sachs Ltd")  # typo
    assert (c.company_id, c.method) == (4, "fuzzy")
    assert resolver.match_name("Metaswitch Networks Ltd") == []


def test_short_brands_still_meet_their_longer_names():
    # "ibm" (3 letters) sits in a shorter block than "ibm services ..."; it used to never meet it.
    r = Resolver([(1, {"ibm"}), (2, {"3m"})], trusted={1})
    [c] = r.match_name("IBM Services Center Benelux B.V.")
    assert (c.company_id, c.method, c.tier) == (1, "prefix", REVIEW)  # short: never automatic
    assert r.match_name("IBM International Group B.V.")[0].method == "prefix"
    assert r.match_name("3M Technologies Ltd")[0].company_id == 2
    assert r.match_name("IBMX Bakery Ltd") == []  # a different word, not "ibm" + more
    assert r.match_name("IBM Butter Ltd") == []  # still needs a corporate word
    assert r.match_name("IBM UK Ltd")[0].method == "exact"


def test_best_only_returns_unambiguous_auto(resolver):
    assert resolver.best("Google UK Ltd").company_id == 1
    assert resolver.best("Apple (UK) Ltd") is None
    assert resolver.best("Nothing Like It Ltd") is None


# -- seeds ---------------------------------------------------------------------------------------


def test_sp500_file_and_share_classes():
    sp = read_sp500()
    assert len(sp) == 503
    merged, _ = merge_seeds(sp)
    assert len(merged) == 500  # Alphabet, Fox, News Corp have two share classes each


def test_merge_across_lists():
    merged, merges = merge_seeds(read_sp500() + read_tech())
    by_name = {m.name: m for m in merged}
    google = by_name["Google"]
    assert google.lists == {"sp500", "tech"} and google.is_tech and google.ticker in {"GOOGL", "GOOG"}
    assert "Alphabet Inc." in google.names
    assert by_name["Booking.com"].lists == {"sp500", "tech"}
    assert by_name["Block"].lists == {"sp500", "tech"}
    assert "Square" in by_name["Block"].names
    assert by_name["Accenture"].hq_country == "IE"
    assert not any(m.name == "Alphabet Inc." for m in merged)


@pytest.fixture
def db(session_factory):
    with session_factory() as s:
        yield s


def test_load_seeds_is_idempotent(db):
    first = load_seeds(db)
    db.commit()
    assert first.companies == first.created
    assert first.sp500 == 500 and first.both >= 30

    google = db.scalars(select(CanonicalCompany).where(CanonicalCompany.canonical_name == "Google")).one()
    assert {cl.list_key for cl in google.lists} == {"sp500", "tech"}
    assert {a.alias_key for a in google.aliases} >= {"alphabet", "deepmind"}

    second = load_seeds(db)
    db.commit()
    assert (second.created, second.updated) == (0, first.companies)
    assert db.scalar(select(func.count()).select_from(CanonicalCompany)) == first.companies
    assert db.scalar(select(func.count()).select_from(CompanyAlias)) == first.aliases


def test_stale_seed_companies(db):
    load_seeds(db)
    gone = CanonicalCompany(canonical_name="Gone Inc", name_key="gone", seed_key="gone")
    kept = CanonicalCompany(canonical_name="Kept Inc", name_key="kept", seed_key="kept")
    db.add_all([gone, kept])
    db.flush()
    db.add_all([CompanyList(company_id=gone.id, list_key="sp500"),
                CompanyList(company_id=kept.id, list_key="sp500"),
                SponsorshipSignal(company_id=kept.id, source="uk_register", country="GB")])
    db.commit()

    report = load_seeds(db)
    db.commit()
    assert report.dropped_from_lists == 2
    assert db.get(CanonicalCompany, gone.id) is None  # unreferenced: deleted
    db.refresh(kept)
    assert kept.seed_key is None and kept.lists == []  # referenced: kept, no longer a seed


def test_resolver_from_db(db):
    load_seeds(db)
    db.commit()
    r = Resolver.from_db(db)
    assert len(r) == db.scalar(select(func.count()).select_from(CanonicalCompany))
    google_id = db.scalar(select(CanonicalCompany.id).where(CanonicalCompany.canonical_name == "Google"))
    assert r.best("Google (UK) Limited").company_id == google_id
    assert r.best("Facebook UK Ltd") is not None  # alias of Meta
    assert r.best("Dover Ltd") is None  # S&P single word: review only
    # aliases.csv: an S&P company's operating name, here "The Dow Chemical Company" for Dow Inc.
    dow_id = db.scalar(select(CanonicalCompany.id).where(CanonicalCompany.canonical_name == "Dow Inc."))
    assert r.best("THE DOW CHEMICAL COMPANY").company_id == dow_id
    assert r.best("Dow Inc") is None  # the short S&P name itself still needs review


# -- review queue --------------------------------------------------------------------------------


def test_review_queue_roundtrip(db, tmp_path):
    load_seeds(db)
    db.commit()
    r = Resolver.from_db(db)
    items = [(str(i), name, r.match_name(name)[0]) for i, name in
             enumerate(["Apple Europe Limited", "Amazon UK Services Ltd", "Dover Ltd"], start=1)]
    assert review.queue(db, "uk_register", items) == 3
    assert review.queue(db, "uk_register", items) == 0  # pairs are unique
    db.commit()

    path = tmp_path / "pending.csv"
    assert review.export_csv(db, path) == 3
    rows = path.read_text().splitlines()
    header, body = rows[0], rows[1:]
    decisions = {"Apple Europe Limited": "approve", "Amazon UK Services Ltd": "y", "Dover Ltd": "reject"}
    out = [header] + [line.replace(",,", f",{decisions[n]},", 1) for line in body
                      for n in decisions if n in line]
    path.write_text("\n".join(out) + "\n")
    assert review.import_csv(db, path) == (2, 1, 0)
    db.commit()

    statuses = dict(db.execute(select(MatchCandidate.source_name, MatchCandidate.status)).all())
    assert statuses == {"Apple Europe Limited": ReviewStatus.approved,
                        "Amazon UK Services Ltd": ReviewStatus.approved,
                        "Dover Ltd": ReviewStatus.rejected}
    assert review.pending(db) == []
    assert review.queue(db, "uk_register", items) == 0  # decisions persist on re-run
