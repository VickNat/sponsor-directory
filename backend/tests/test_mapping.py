"""Mapping register records onto canonical companies, and the signals built from them."""

import pytest
from sqlalchemy import func, select

from app.entities import review
from app.entities.mapping import map_registers
from app.entities.seeds import load_seeds
from app.ingest import ingest
from app.models import (
    CanonicalCompany,
    Company,
    CompanySourceLink,
    MatchCandidate,
    ReviewStatus,
    SponsorshipSignal,
)
from tests.helpers import ListSource, day, rec


class NLList(ListSource, register=False):
    key = "nltest"
    country = "NL"


UK_DAY0 = [
    rec("Google (UK) Limited"),
    rec("Apple (UK) Limited", city="London"),            # ambiguous brand -> review
    rec("Acme Widgets Ltd", city="London"),
    rec("Acme Widgets Ltd", city="Leeds"),                # same name, another site: same company
    rec("Netflix International Ltd"),                     # trusted brand + structural word -> auto
    rec("Unrelated Bakery Ltd", city="Bath", route="Skilled Worker"),
]
NL_DAY0 = [
    rec("Google Netherlands B.V.", city=None, country="NL", registration_id="34198589",
        route="Recognised sponsor: work"),
    rec("Acme Widgets B.V.", city=None, country="NL", registration_id="00012345",
        route="Recognised sponsor: work"),
]


@pytest.fixture
def db(session_factory):
    with session_factory() as s:
        yield s


@pytest.fixture
def world(session_factory, db):
    load_seeds(db)
    db.commit()
    ingest(ListSource(UK_DAY0), session_factory=session_factory, now=day(0))
    ingest(NLList(NL_DAY0), session_factory=session_factory, now=day(0))
    return session_factory


def canonical_of(db, name: str) -> CanonicalCompany:
    return db.scalars(
        select(CanonicalCompany)
        .join(CompanySourceLink, CompanySourceLink.company_id == CanonicalCompany.id)
        .join(Company, Company.id == CompanySourceLink.source_company_id)
        .where(Company.name == name)
    ).first()


def signals(db, company_id: int) -> dict[tuple[str, str], SponsorshipSignal]:
    return {(s.source, s.country): s for s in
            db.scalars(select(SponsorshipSignal).where(SponsorshipSignal.company_id == company_id))}


def run_map(db):
    report = map_registers(db)
    db.commit()
    db.expire_all()
    return report


def test_first_map_links_seeds_singletons_and_queues_review(world, db):
    report = run_map(db)
    assert report.records == 8

    google = canonical_of(db, "Google (UK) Limited")
    assert google.canonical_name == "Google" and google.seed_key == "google"
    assert canonical_of(db, "Google Netherlands B.V.").id == google.id  # one company, two countries
    sig = signals(db, google.id)
    assert set(sig) == {("test", "GB"), ("nltest", "NL")}
    assert sig[("nltest", "NL")].details["registration_ids"] == ["34198589"]
    assert sig[("test", "GB")].can_sponsor and sig[("test", "GB")].year == 0

    assert canonical_of(db, "Netflix International Ltd").canonical_name == "Netflix"

    apple_singleton = canonical_of(db, "Apple (UK) Limited")
    assert apple_singleton.seed_key is None  # parked on a singleton until reviewed
    pending = {mc.source_name for mc, _ in review.pending(db)}
    assert "Apple (UK) Limited" in pending

    acme_uk_london = canonical_of(db, "Acme Widgets Ltd")
    acme_ids = set(db.scalars(
        select(CompanySourceLink.company_id).join(Company, Company.id == CompanySourceLink.source_company_id)
        .where(Company.name == "Acme Widgets Ltd")))
    assert acme_ids == {acme_uk_london.id}  # London + Leeds sites -> one company
    assert sorted(signals(db, acme_uk_london.id)[("test", "GB")].details["locations"]) == ["Leeds", "London"]
    assert canonical_of(db, "Acme Widgets B.V.").id != acme_uk_london.id  # other country: separate

    assert report.singletons_created == 4  # Apple, Acme UK, Unrelated Bakery, Acme NL


def test_map_is_idempotent(world, db):
    run_map(db)
    companies = db.scalar(select(func.count()).select_from(CanonicalCompany))
    report = run_map(db)
    assert (report.links_created, report.links_changed, report.singletons_created,
            report.singletons_deleted, report.review_queued) == (0, 0, 0, 0, 0)
    assert db.scalar(select(func.count()).select_from(CanonicalCompany)) == companies


def test_approving_a_review_moves_the_record_and_cleans_up(world, db):
    run_map(db)
    singleton_id = canonical_of(db, "Apple (UK) Limited").id
    [mc] = [mc for mc, _ in review.pending(db) if mc.source_name == "Apple (UK) Limited"]
    review.decide(db, [mc.id], ReviewStatus.approved)
    db.commit()

    report = run_map(db)
    apple = canonical_of(db, "Apple (UK) Limited")
    assert apple.canonical_name == "Apple" and apple.seed_key is not None
    assert report.links_changed == 1 and report.singletons_deleted == 1
    assert db.get(CanonicalCompany, singleton_id) is None
    assert ("test", "GB") in signals(db, apple.id)


def test_rejected_review_is_not_asked_again(world, db):
    run_map(db)
    [mc] = [mc for mc, _ in review.pending(db) if mc.source_name == "Apple (UK) Limited"]
    review.decide(db, [mc.id], ReviewStatus.rejected)
    db.commit()
    run_map(db)
    assert canonical_of(db, "Apple (UK) Limited").seed_key is None
    assert all(m.source_name != "Apple (UK) Limited" for m, _ in review.pending(db))
    assert db.scalar(select(func.count()).select_from(MatchCandidate)
                     .where(MatchCandidate.source_name == "Apple (UK) Limited")) == 1


def test_removed_records_keep_their_link_but_stop_sponsoring(world, session_factory, db):
    run_map(db)
    ingest(ListSource([r for r in UK_DAY0 if r.name != "Unrelated Bakery Ltd"]),
           session_factory=session_factory, now=day(1))
    run_map(db)
    bakery = canonical_of(db, "Unrelated Bakery Ltd")
    sig = signals(db, bakery.id)[("test", "GB")]
    assert sig.can_sponsor is False and sig.details["active_records"] == 0
    assert sig.details["routes"] == ["Skilled Worker"]  # what it used to sponsor


def test_registration_number_keeps_same_name_entries_apart(session_factory, db):
    rows = [rec("Acme B.V.", city=None, country="NL", registration_id=n, route="Recognised sponsor: work")
            for n in ("00012345", "00067890")]
    ingest(NLList(rows), session_factory=session_factory, now=day(0))
    assert db.scalar(select(func.count()).select_from(Company)) == 2
    assert {c.registration_id for c in db.scalars(select(Company))} == {"00012345", "00067890"}
