"""`cli sync`: copying local curation (review decisions, USCIS data) into another database.

The source is always SQLite (the local database). The target is the test database, so with
TEST_POSTGRES_URL set this covers the real SQLite -> Postgres (Neon) path.
"""

from collections import Counter

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app import sync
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
    USCISPetitioner,
    USCISPetitionerYear,
    USCISTaxID,
)
from tests.conftest import BACKEND, migrate
from tests.helpers import ListSource, day, rec

UK = [
    rec("Google (UK) Limited"),
    rec("Apple (UK) Limited"),  # ambiguous brand: queued for review, approved in the source
    rec("Acme Widgets Ltd", city="Leeds"),
]


def company_id(s, name: str) -> int:
    return s.scalar(select(CanonicalCompany.id).where(CanonicalCompany.canonical_name == name))


def record_id(s, name: str) -> int:
    return s.scalar(select(Company.id).where(Company.name == name))


def linked_company(s, record_name: str) -> CanonicalCompany:
    return s.scalars(
        select(CanonicalCompany)
        .join(CompanySourceLink, CompanySourceLink.company_id == CanonicalCompany.id)
        .where(CompanySourceLink.source_company_id == record_id(s, record_name))
    ).one()


@pytest.fixture
def source(tmp_path):
    """The local database: registers mapped, Apple approved in review, US names and counts."""
    engine = migrate(f"sqlite:///{tmp_path / 'source.db'}")
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as s:
        load_seeds(s)
        s.commit()
    ingest(ListSource([rec("Old Gone Ltd"), *UK]), session_factory=factory, now=day(0))
    with factory() as s:
        map_registers(s)
        [apple] = [mc for mc, _ in review.pending(s) if mc.source_name == "Apple (UK) Limited"]
        review.decide(s, [apple.id], ReviewStatus.approved)
        # A decision about a record the target's register doesn't have.
        s.add(MatchCandidate(company_id=company_id(s, "Apple"), source="test",
                             source_ref=str(record_id(s, "Old Gone Ltd")), source_name="Old Gone Ltd",
                             method="prefix", score=90, status=ReviewStatus.approved))
        google = company_id(s, "Google")
        for name, status in (("GOOGLE LLC", ReviewStatus.approved), ("GOOGLE FIBER INC", ReviewStatus.rejected)):
            s.add(MatchCandidate(company_id=google, source="us_uscis", source_ref=name, source_name=name,
                                 method="prefix", score=90, status=status))
        p = USCISPetitioner(company_id=google, name="GOOGLE LLC", state="CA", method="exact",
                            discovered_from="files test")
        s.add(p)
        s.flush()
        s.add_all([
            USCISPetitionerYear(petitioner_id=p.id, fiscal_year=2024, approvals_new=1051,
                                approvals_total=5364, denials_total=65, measures={"New Employment Approval": 1051}),
            USCISPetitionerYear(petitioner_id=p.id, fiscal_year=2025, approvals_new=900,
                                approvals_total=4000, denials_total=40),
            USCISTaxID(company_id=google, tax_id="3581", approvals=900, discovered_from="files test"),
        ])
        map_registers(s)
        s.commit()
    yield engine
    engine.dispose()


@pytest.fixture
def target(session_factory):
    """Production: same registers, ingested in another order (so ids differ), plus stale US data."""
    with session_factory() as s:
        load_seeds(s)
        s.commit()
    ingest(ListSource([rec("Zeta Holdings Ltd"), rec("Yarrow Foods Ltd"), *reversed(UK)]),
           session_factory=session_factory, now=day(0))
    with session_factory() as s:
        map_registers(s)
        s.add(USCISPetitioner(company_id=company_id(s, "Meta"), name="META COMPANY", method="exact+state",
                              discovered_from="files test"))
        s.commit()
    return session_factory


def test_sync_copies_decisions_by_identity_and_mirrors_uscis(source, target, migrated_engine):
    with sessionmaker(bind=source)() as s:
        source_apple = record_id(s, "Apple (UK) Limited")
    with target() as t:
        assert record_id(t, "Apple (UK) Limited") != source_apple  # the ids really differ
        assert linked_company(t, "Apple (UK) Limited").seed_key is None  # parked until synced

    r = sync.run(source, migrated_engine)
    assert r.decisions == Counter({("test", "approved"): 1, ("us_uscis", "approved"): 1,
                                   ("us_uscis", "rejected"): 1})
    assert r.missing_records == ["test: Old Gone Ltd"]
    assert (r.petitioners, r.petitioner_years, r.tax_ids, r.us_signals) == (1, 2, 1, 2)
    assert r.map is None  # re-mapping is left to the target's next refresh run

    with target() as t:
        [decided] = t.scalars(select(MatchCandidate).where(MatchCandidate.source == "test")).all()
        assert decided.status is ReviewStatus.approved
        assert decided.source_ref == str(record_id(t, "Apple (UK) Limited"))  # the target's id
        assert not review.pending(t)  # the pending item for the decided pair is gone
        assert linked_company(t, "Apple (UK) Limited").seed_key is None  # until the next map

        report = map_registers(t)  # what the refresh workflow does next
        t.commit()
        assert report.links_changed == 1 and report.singletons_deleted == 1 and report.review_queued == 0
        apple = linked_company(t, "Apple (UK) Limited")
        assert apple.canonical_name == "Apple"  # the approval moved the record onto the seed

        google = company_id(t, "Google")
        [pet] = t.scalars(select(USCISPetitioner)).all()  # META COMPANY is gone: a mirror
        assert (pet.name, pet.company_id, pet.state) == ("GOOGLE LLC", google, "CA")
        years = {y.fiscal_year: y for y in t.scalars(select(USCISPetitionerYear))}
        assert years[2024].approvals_new == 1051 and years[2024].measures == {"New Employment Approval": 1051}
        assert t.scalar(select(USCISTaxID.tax_id).where(USCISTaxID.company_id == google)) == "3581"
        us = t.scalars(select(SponsorshipSignal).where(SponsorshipSignal.company_id == google,
                                                       SponsorshipSignal.source == "us_uscis")).all()
        assert {s.year: s.approvals_new for s in us} == {2024: 1051, 2025: 900}
        assert t.get(CanonicalCompany, google).sponsor_countries == "GB,US"


def test_remap_applies_the_merges_in_the_same_transaction(source, target, migrated_engine):
    r = sync.run(source, migrated_engine, remap=True)
    assert r.map.links_changed == 1 and r.map.singletons_deleted == 1 and r.map.review_queued == 0
    with target() as t:
        assert linked_company(t, "Apple (UK) Limited").canonical_name == "Apple"


def test_sync_is_idempotent(source, target, migrated_engine):
    sync.run(source, migrated_engine, remap=True)
    again = sync.run(source, migrated_engine, remap=True)
    assert again.map.links_changed == 0 and again.map.review_queued == 0
    with target() as t:
        assert t.scalar(select(func.count()).select_from(MatchCandidate)) == 3
        assert t.scalar(select(func.count()).select_from(USCISPetitioner)) == 1
        assert t.scalar(select(func.count()).select_from(USCISPetitionerYear)) == 2


def test_dry_run_writes_nothing(source, target, migrated_engine):
    r = sync.run(source, migrated_engine, dry_run=True, remap=True)
    assert r.petitioners == 1 and r.map.links_changed == 1  # reports what would happen
    with target() as t:
        assert set(t.scalars(select(USCISPetitioner.name))) == {"META COMPANY"}
        assert linked_company(t, "Apple (UK) Limited").seed_key is None
        assert [mc.source_name for mc, _ in review.pending(t)] == ["Apple (UK) Limited"]


def test_refuses_unseeded_or_unmigrated_targets(source, migrated_engine, tmp_path):
    with pytest.raises(sync.SyncError, match="no seed companies"):
        sync.run(source, migrated_engine)

    url = f"sqlite:///{tmp_path / 'old.db'}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "0007")
    old = create_engine(url)
    with pytest.raises(sync.SyncError, match="at migration 0007"):
        sync.run(source, old)
    old.dispose()
