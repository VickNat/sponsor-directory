"""Buying Pro through Dodo: signed webhooks grant and refund passes; checkout and price sync."""

import base64
import json
import re
import time
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app import billing
from app.config import Settings
from app.main import create_app
from app.models import BillingPayment, UserPlan, utcnow
from tests import test_me
from tests.test_me import as_user

client = test_me.client  # users u1/u2 with sessions tok-1/tok-2
SECRET = "whsec_" + base64.b64encode(b"a test secret of thirty-two bytes").decode()
SETTINGS = dict(scheduler_enabled=False, dodo_api_key="dodo_test_x", dodo_webhook_secret=SECRET,
                dodo_product_month="pdt_month", dodo_product_quarter="pdt_quarter", site_url="https://landfall.test")


@pytest.fixture
def paid(client, session_factory):
    with TestClient(create_app(Settings(**SETTINGS), session_factory)) as c:
        yield c


def send(c, event: dict, secret: str = SECRET):
    body = json.dumps(event).encode()
    ts = int(time.time())
    headers = {"webhook-id": "msg_1", "webhook-timestamp": str(ts), "webhook-signature": billing.sign(secret, "msg_1", ts, body),
               "content-type": "application/json"}
    return c.post("/billing/dodo", content=body, headers=headers)


def payment(pid: str, product: str = "pdt_month", user: str = "u1") -> dict:
    return {"business_id": "bus_1", "type": "payment.succeeded", "timestamp": "2026-12-12T00:00:00Z",
            "data": {"payment_id": pid, "product_cart": [{"product_id": product, "quantity": 1}],
                     "metadata": {"user_id": user}, "total_amount": 900, "currency": "USD",
                     "customer": {"email": "u1@example.com"}}}


def days_left(session_factory, user="u1") -> int:
    with session_factory() as s:
        row = s.get(UserPlan, user)
        return 0 if row is None or row.period_end is None else round((row.period_end - utcnow()) / timedelta(days=1))


def test_signatures():
    body, ts = b'{"x":1}', int(time.time())
    billing.verify_signature(SECRET, body, {"webhook-id": "m", "webhook-timestamp": str(ts),
                                            "webhook-signature": "v1,nope " + billing.sign(SECRET, "m", ts, body)})
    for headers in (
        {"webhook-id": "m", "webhook-timestamp": str(ts), "webhook-signature": billing.sign(SECRET, "m", ts, b"other")},
        {"webhook-id": "m", "webhook-timestamp": str(ts - 3600), "webhook-signature": billing.sign(SECRET, "m", ts - 3600, body)},
        {"webhook-id": "m", "webhook-timestamp": str(ts)},
    ):
        with pytest.raises(billing.BadSignature):
            billing.verify_signature(SECRET, body, headers)


def test_payment_grants_once_and_refund_takes_back(paid, session_factory):
    other = "whsec_" + base64.b64encode(b"someone else's secret").decode()
    assert send(paid, payment("pay_1"), secret=other).status_code == 401
    assert days_left(session_factory) == 0
    assert send(paid, payment("pay_1")).status_code == 204
    assert days_left(session_factory) == 30
    assert send(paid, payment("pay_1")).status_code == 204  # delivered twice: granted once
    assert days_left(session_factory) == 30
    assert send(paid, payment("pay_2", "pdt_quarter")).status_code == 204  # stacks after the first
    assert days_left(session_factory) == 120
    assert paid.get("/me/plan", headers=as_user()).json()["plan"] == "pro"
    refund = {"type": "refund.succeeded", "data": {"payment_id": "pay_2", "refund_id": "ref_1"}}
    assert send(paid, refund).status_code == 204
    assert days_left(session_factory) == 30
    send(paid, refund)  # again: nothing more taken
    assert days_left(session_factory) == 30
    with session_factory() as s:
        assert s.get(BillingPayment, "pay_2").status == "refunded"
    # Not ours: unknown product, or no user in the metadata.
    send(paid, payment("pay_3", "pdt_other"))
    send(paid, {**payment("pay_4"), "data": {**payment("pay_4")["data"], "metadata": {}}})
    with session_factory() as s:
        assert s.get(BillingPayment, "pay_3") is None and s.get(BillingPayment, "pay_4") is None


def test_checkout(paid, client, monkeypatch):
    seen = {}

    def dodo(request: httpx.Request) -> httpx.Response:
        seen["path"], seen["auth"], seen["body"] = request.url.path, request.headers["authorization"], json.loads(request.content)
        return httpx.Response(200, json={"session_id": "cks_1", "checkout_url": "https://test.checkout/abc"})

    monkeypatch.setattr(billing, "client", lambda s: httpx.Client(base_url="https://test.dodopayments.com",
                                                                 transport=httpx.MockTransport(dodo),
                                                                 headers={"Authorization": f"Bearer {s.dodo_api_key}"}))
    r = paid.post("/me/billing/checkout", json={"pass": "quarter", "country": "et"}, headers=as_user())
    assert r.status_code == 200 and r.json() == {"url": "https://test.checkout/abc"}
    b = seen["body"]
    assert seen["path"] == "/checkouts" and seen["auth"] == "Bearer dodo_test_x"
    assert b["product_cart"] == [{"product_id": "pdt_quarter", "quantity": 1}]
    assert b["metadata"]["user_id"] == "u1" and b["customer"]["email"] == "u1@example.com"
    assert b["billing_address"] == {"country": "ET"} and b["return_url"] == "https://landfall.test/pricing?checkout=done"
    assert paid.post("/me/billing/checkout", json={"pass": "quarter"}).status_code == 401  # signed in only
    assert client.post("/me/billing/checkout", json={"pass": "month"}, headers=as_user()).status_code == 503  # not configured


def test_sync_prices():
    calls = []

    def dodo(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path, json.loads(request.content) if request.content else None))
        if request.method == "GET":
            return httpx.Response(200, json={"items": [
                {"id": "lp_1", "country_code": "BR", "amount": 500, "currency": "USD"},  # already right
                {"id": "lp_2", "country_code": "ET", "amount": 400, "currency": "USD"},  # wrong: tier C is $3
            ]})
        return httpx.Response(200, json={})

    settings = Settings(**{**SETTINGS, "dodo_product_quarter": None})
    with httpx.Client(base_url="https://x", transport=httpx.MockTransport(dodo)) as http:
        out = billing.sync_prices(http, settings)
    posts = [c for c in calls if c[0] == "POST"]
    patches = [c for c in calls if c[0] == "PATCH"]
    assert patches[0] == ("PATCH", "/products/pdt_month", {"pricing_mode": "by_country"})
    assert ("PATCH", "/products/pdt_month/localized-prices/lp_2", {"amount": 300, "currency": "USD"}) in patches
    assert not any(c[2]["country_code"] in billing.TIER_A for c in posts)  # tier A pays the base price
    assert {"amount": 300, "currency": "USD", "country_code": "NG"} in [c[2] for c in posts]
    assert len(posts) + 2 == len(billing.ALL_COUNTRIES - billing.TIER_A)  # BR and ET existed
    assert "month" in out[0]


def test_tiers_match_the_pricing_page():
    ts = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "pricing.ts").read_text()
    tiers = re.findall(r'const ([AB]) = new Set\(\(("[^;]+?")\)\.split', ts)
    found = {k: set(re.sub(r'"\s*\+\s*"', "", v).strip('"').split()) for k, v in tiers}
    assert found == {"A": billing.TIER_A, "B": billing.TIER_B}
    assert billing.TIER_A | billing.TIER_B <= billing.ALL_COUNTRIES | {"XK"}
