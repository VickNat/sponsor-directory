"""Ingestion: upsert, change detection, run bookkeeping and health checks."""

from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app import ingest as ingest_mod
from app.ingest import IngestionInProgress, ingest
from app.models import ChangeEvent, Company, IngestionRun, Licence, RunStatus, Status
from app.sources import RegisterSource, Snapshot, SourceError, SponsorRecord

T0 = datetime(2026, 11, 1, 6, 0, tzinfo=timezone.utc)


def day(n: int) -> datetime:
    return T0 + timedelta(days=n)


def rec(name: str, city: str | None = "London", route: str = "Skilled Worker", region: str | None = None,
        rating: str = "A") -> SponsorRecord:
    return SponsorRecord(name=name, country="GB", city=city, region=region, visa_route=route,
                         tier="Worker", rating=rating, source_url="https://example.org/register")


class ListSource(RegisterSource, register=False):
    key = "test"
    country = "GB"
    display_name = "Test register"
    homepage_url = "https://example.org/register"

    def __init__(self, records: list[SponsorRecord], fail_after: int | None = None):
        super().__init__()
        self.records = records
        self.fail_after = fail_after

    def fetch(self) -> Iterator[SponsorRecord]:
        self.snapshot = Snapshot(file_url="https://example.org/register.csv", published_at=T0)
        for i, r in enumerate(self.records):
            if i == self.fail_after:
                raise SourceError("connection reset mid-download")
            yield r


BASE = [
    rec("Acme Ltd"),
    rec("Globex Corporation"),
    rec("Globex Corporation", route="Global Business Mobility: Senior or Specialist Worker"),
    rec("Globex Corporation", city="Bristol"),
    rec("Initech Ltd", city="Leeds", region="West Yorkshire"),
]


@pytest.fixture
def run(session_factory):
    def _run(records, at, **kw) -> IngestionRun:
        return ingest(ListSource(records, kw.pop("fail_after", None)), session_factory=session_factory,
                      now=at, batch_size=kw.pop("batch_size", 2), **kw)
    return _run


@pytest.fixture
def db(session_factory):
    with session_factory() as s:
        yield s


def companies(db) -> dict[tuple[str, str | None], Company]:
    db.expire_all()
    return {(c.name, c.city): c for c in db.scalars(select(Company))}


def events(db, run_id: int) -> set[tuple]:
    rows = db.execute(
        select(ChangeEvent.entity, ChangeEvent.kind, Company.name, Company.city, ChangeEvent.visa_route)
        .join(Company, Company.id == ChangeEvent.company_id)
        .where(ChangeEvent.run_id == run_id)
    ).all()
    return {(e.value, k.value, n, c, r) for e, k, n, c, r in rows}


def snapshot_state(db):
    """Everything a failed run must leave untouched."""
    db.expire_all()
    cos = sorted((c.name, c.city, c.status, c.first_seen, c.last_seen) for c in db.scalars(select(Company)))
    lics = sorted((l.company_id, l.visa_route, l.status, l.last_seen) for l in db.scalars(select(Licence)))
    n_events = db.scalar(select(func.count()).select_from(ChangeEvent))
    return cos, lics, n_events


# -- happy path ----------------------------------------------------------------------------------


def test_baseline_run_loads_everything_without_events(run, db):
    r = run(BASE, day(0))

    assert r.status is RunStatus.success
    assert (r.rows_fetched, r.added, r.removed) == (5, 4, 0)
    assert r.source_file_url == "https://example.org/register.csv"
    assert r.source_published_at == T0
    assert r.finished_at is not None and r.error is None

    cos = companies(db)
    assert set(cos) == {("Acme Ltd", "London"), ("Globex Corporation", "London"),
                        ("Globex Corporation", "Bristol"), ("Initech Ltd", "Leeds")}
    assert all(c.first_seen == c.last_seen == day(0) and c.status is Status.active for c in cos.values())
    assert {l.visa_route for l in cos[("Globex Corporation", "London")].licences} == {
        "Skilled Worker", "Global Business Mobility: Senior or Specialist Worker"}
    assert cos[("Initech Ltd", "Leeds")].region == "West Yorkshire"
    assert db.scalar(select(func.count()).select_from(ChangeEvent)) == 0  # baseline


def test_identical_rerun_only_bumps_last_seen(run, db):
    run(BASE, day(0))
    r = run(BASE, day(1))

    assert (r.status, r.added, r.removed) == (RunStatus.success, 0, 0)
    assert events(db, r.id) == set()
    for c in companies(db).values():
        assert (c.first_seen, c.last_seen, c.status) == (day(0), day(1), Status.active)
        assert all(l.last_seen == day(1) for l in c.licences)


def test_additions_removals_and_route_changes(run, db):
    run(BASE, day(0))
    changed = [
        rec("Acme Ltd"),
        rec("Acme Ltd", route="Creative Worker"),            # existing company gains a route
        rec("Globex Corporation"),                           # Globex London loses its GBM route
        rec("Globex Corporation", city="Bristol"),
        rec("Hooli Ltd", city="Cambridge"),                   # new company
        rec("Hooli Ltd", city="Cambridge", route="Scale-up"),
        # Initech Leeds disappears
    ]
    r = run(changed, day(1))

    assert (r.status, r.rows_fetched, r.added, r.removed) == (RunStatus.success, 6, 1, 1)
    assert events(db, r.id) == {
        ("company", "added", "Hooli Ltd", "Cambridge", None),
        ("company", "removed", "Initech Ltd", "Leeds", None),
        ("licence", "added", "Acme Ltd", "London", "Creative Worker"),
        ("licence", "removed", "Globex Corporation", "London",
         "Global Business Mobility: Senior or Specialist Worker"),
    }  # no per-route events for the wholly new or wholly removed company

    cos = companies(db)
    initech = cos[("Initech Ltd", "Leeds")]
    assert (initech.status, initech.removed_at, initech.last_seen) == (Status.removed, day(1), day(0))
    assert all(l.status is Status.removed for l in initech.licences)  # soft-deleted, not deleted
    gbm = next(l for l in cos[("Globex Corporation", "London")].licences if l.visa_route.startswith("Global"))
    assert (gbm.status, gbm.removed_at) == (Status.removed, day(1))
    assert cos[("Hooli Ltd", "Cambridge")].first_seen == day(1)


def test_removed_company_comes_back_as_readded(run, db):
    run(BASE, day(0))
    run([r for r in BASE if r.name != "Initech Ltd"], day(1))
    r = run(BASE, day(2))

    assert (r.added, r.removed) == (1, 0)
    assert events(db, r.id) == {("company", "readded", "Initech Ltd", "Leeds", None)}
    initech = companies(db)[("Initech Ltd", "Leeds")]
    assert (initech.status, initech.removed_at, initech.first_seen, initech.last_seen) == (
        Status.active, None, day(0), day(2))
    assert all(l.status is Status.active and l.removed_at is None for l in initech.licences)


def test_route_removed_then_restored_is_a_licence_readd(run, db):
    run(BASE, day(0))
    run([r for r in BASE if not r.visa_route.startswith("Global")], day(1))
    r = run(BASE, day(2))
    assert events(db, r.id) == {("licence", "readded", "Globex Corporation", "London",
                                 "Global Business Mobility: Senior or Specialist Worker")}
    assert r.added == 0  # company-level counts only


def test_duplicate_rows_are_merged(run, db):
    rows = [
        rec("Umbrella PLC", city="Reading"),
        rec("UMBRELLA PLC", city="READING", region="Berkshire", rating="B"),  # same company + route
        rec("umbrella plc", city="reading"),                                   # lands in a later batch
    ]
    r = run(rows, day(0), batch_size=2)
    assert r.status is RunStatus.success
    [c] = companies(db).values()
    assert (c.name, c.city, c.region) == ("Umbrella PLC", "Reading", "Berkshire")  # first spelling, county filled
    assert len(c.licences) == 1


def test_display_spelling_follows_source_across_runs(run, db):
    run([rec("ACME LTD")], day(0))
    run([rec("Acme Ltd")], day(1))
    [c] = companies(db).values()
    assert (c.name, c.first_seen) == ("Acme Ltd", day(0))


# -- health checks -------------------------------------------------------------------------------


def test_zero_rows_fails_and_leaves_data_untouched(run, db):
    run(BASE, day(0))
    before = snapshot_state(db)

    r = run([], day(1))

    assert r.status is RunStatus.failed
    assert "0 rows" in r.error and r.rows_fetched == 0
    assert snapshot_state(db) == before


def test_zero_rows_on_first_run_also_fails(run, db):
    r = run([], day(0))
    assert r.status is RunStatus.failed
    assert db.scalar(select(func.count()).select_from(Company)) == 0


def test_mid_stream_error_rolls_back_partial_upserts(run, db):
    run(BASE, day(0))
    before = snapshot_state(db)

    # Two batches (size 2) are upserted before the source blows up on row 5 of 6.
    r = run(BASE + [rec("Newco Ltd")], day(1), fail_after=5, batch_size=2)

    assert r.status is RunStatus.failed
    assert "SourceError" in r.error and "connection reset" in r.error
    assert r.rows_fetched == 5
    assert r.source_file_url == "https://example.org/register.csv"
    assert snapshot_state(db) == before  # no new rows, no bumped last_seen, nothing removed


def test_large_drop_fails_unless_forced(run, db):
    run(BASE, day(0))
    before = snapshot_state(db)

    r = run(BASE[:2], day(1))  # 2 of 5 rows = 40% < 50%
    assert r.status is RunStatus.failed
    assert "under 50%" in r.error
    assert snapshot_state(db) == before

    r = run(BASE[:2], day(2), force=True)
    assert (r.status, r.removed) == (RunStatus.success, 2)


def test_ratio_compares_against_last_successful_run(run, db):
    run(BASE, day(0))
    run([], day(1))                       # failed run must not become the comparison point
    r = run(BASE[:2], day(2))
    assert r.status is RunStatus.failed and "(5)" in r.error


# -- concurrency / bookkeeping -------------------------------------------------------------------


def test_refuses_while_another_ingestion_holds_the_lock(run):
    assert ingest_mod._lock.acquire(blocking=False)
    try:
        with pytest.raises(IngestionInProgress):
            run(BASE, day(0))
    finally:
        ingest_mod._lock.release()


def _insert_running(db, started: datetime) -> int:
    r = IngestionRun(source="test", started_at=started, status=RunStatus.running,
                     rows_fetched=0, added=0, removed=0)
    db.add(r)
    db.commit()
    return r.id


def test_recent_running_row_blocks_a_new_run(run, db):
    _insert_running(db, day(0) - timedelta(minutes=5))
    with pytest.raises(IngestionInProgress, match="still running"):
        run(BASE, day(0))


def test_stale_running_row_is_marked_failed(run, db):
    stale_id = _insert_running(db, day(0) - timedelta(hours=2))
    r = run(BASE, day(0))
    assert r.status is RunStatus.success
    db.expire_all()
    stale = db.get(IngestionRun, stale_id)
    assert stale.status is RunStatus.failed and "interrupted" in stale.error


def test_uk_fixture_end_to_end(session_factory, db, tmp_path, uk_sample_bytes):
    from app.sources.uk import UKSponsorRegister

    path = tmp_path / "register.csv"
    path.write_bytes(uk_sample_bytes)
    r = ingest(UKSponsorRegister(local_file=path), session_factory=session_factory, now=day(0))

    # 12 records → 10 companies (Globex has London + Bristol) and 11 licences (one exact duplicate).
    assert (r.status, r.rows_fetched, r.added) == (RunStatus.success, 12, 10)
    assert r.source_file_url == path.resolve().as_uri()
    assert db.scalar(select(func.count()).select_from(Licence)) == 11
    globex = db.scalars(select(Company).where(Company.name == "Globex Corporation", Company.city == "London")).one()
    assert len(globex.licences) == 2
