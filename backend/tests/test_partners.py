"""Partner link clicks: daily counts only."""

from fastapi.testclient import TestClient

from app.api.partners import click_stats
from app.config import Settings
from app.main import create_app


def test_clicks_are_counted_per_day_partner_placement_and_country(session_factory):
    with TestClient(create_app(Settings(scheduler_enabled=False), session_factory)) as client:
        for _ in range(3):
            assert client.post("/partners/click", json={"partner": "wise", "placement": "job_preview",
                                                        "country": "gb"}).status_code == 204
        client.post("/partners/click", json={"partner": "wise", "placement": "company"})
        client.post("/partners/click", json={"partner": "ielts", "placement": "job_preview", "country": "XX"})
        # Ignored: unknown placement, odd partner key.
        assert client.post("/partners/click", json={"partner": "wise", "placement": "footer"}).status_code == 204
        client.post("/partners/click", json={"partner": "Wise!", "placement": "company"})
        assert client.post("/partners/click", json={"partner": "x" * 40, "placement": "company"}).status_code == 422
    with session_factory() as s:
        assert click_stats(s, 30) == [("wise", "job_preview", 3), ("ielts", "job_preview", 1), ("wise", "company", 1)]
