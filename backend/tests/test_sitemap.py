"""GET /sitemap/companies: the company pages worth indexing."""

from fastapi.testclient import TestClient
from sqlalchemy import update

from app.config import Settings
from app.entities.seeds import load_seeds
from app.main import create_app
from app.models import CanonicalCompany


def test_sitemap_lists_sponsoring_well_known_and_multi_country(session_factory):
    with session_factory() as s:
        load_seeds(s)
        s.execute(update(CanonicalCompany).where(CanonicalCompany.canonical_name.in_(["Stripe", "Google"]))
                  .values(sponsor_countries="GB"))
        s.add_all([
            CanonicalCompany(canonical_name="Two Country Ltd", name_key="two country", sponsor_countries="GB,NL"),
            CanonicalCompany(canonical_name="One Country Ltd", name_key="one country", sponsor_countries="GB"),
        ])
        s.commit()
    with TestClient(create_app(Settings(scheduler_enabled=False), session_factory)) as c:
        resp = c.get("/sitemap/companies")
    assert resp.status_code == 200 and resp.headers["cache-control"].startswith("public")
    names = {r["name"] for r in resp.json()}
    # Seeds that don't sponsor anywhere now, and single-register small employers, are left out.
    assert names == {"Stripe", "Google", "Two Country Ltd"}
    assert all({"id", "name", "updated_at"} <= set(r) for r in resp.json())
