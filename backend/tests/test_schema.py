"""The Alembic migration builds exactly the schema the models describe, and constraints hold."""

from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Base, Company, Licence, Status

BACKEND = Path(__file__).resolve().parent.parent


@pytest.fixture
def migrated_engine(tmp_path):
    url = f"sqlite:///{tmp_path / 'test.db'}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = create_engine(url)
    yield engine
    engine.dispose()


def _company(**overrides) -> Company:
    now = datetime(2026, 11, 28, 6, 0, tzinfo=timezone.utc)
    fields = dict(
        source="uk", country="GB", name="Globex Corporation", name_key="globex corporation",
        city="London", city_key="london", region=None, source_url="https://www.gov.uk/x",
        first_seen=now, last_seen=now,
    )
    return Company(**(fields | overrides))


def test_migration_matches_models(migrated_engine):
    with migrated_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_company_with_licences_roundtrip(migrated_engine):
    with Session(migrated_engine) as s:
        c = _company()
        now = c.first_seen
        c.licences = [
            Licence(visa_route="Skilled Worker", tier="Worker", rating="A", first_seen=now, last_seen=now),
            Licence(visa_route="Global Business Mobility: Senior or Specialist Worker", tier="Worker",
                    rating="A", first_seen=now, last_seen=now),
        ]
        s.add(c)
        s.commit()
        s.expire_all()

        loaded = s.get(Company, c.id)
        assert loaded.status is Status.active
        assert len(loaded.licences) == 2
        assert loaded.first_seen == now and loaded.first_seen.tzinfo is not None


def test_company_identity_is_unique(migrated_engine):
    with Session(migrated_engine) as s:
        s.add_all([_company(), _company(name="GLOBEX CORPORATION")])  # same keys, different display
        with pytest.raises(IntegrityError):
            s.commit()


def test_same_name_in_another_city_is_a_separate_company(migrated_engine):
    with Session(migrated_engine) as s:
        s.add_all([_company(), _company(city="Bristol", city_key="bristol")])
        s.commit()


def test_naive_datetimes_are_rejected(migrated_engine):
    with Session(migrated_engine) as s:
        s.add(_company(first_seen=datetime(2026, 11, 28, 6, 0)))
        with pytest.raises(Exception, match="naive datetime"):
            s.commit()
