"""Buying Pro passes through Dodo Payments (merchant of record).

The flow: the site asks POST /me/billing/checkout for a hosted checkout and sends the buyer there;
Dodo then calls POST /billing/dodo (a signed webhook) and we grant the pass. Each payment is
recorded once (billing_payments), so a webhook delivered twice grants once, and a refund takes the
same number of days back.

Prices by country follow the pricing page: the base price is tier A, and each product carries
"localized prices" for tier B and C countries, set by `cli billing sync-prices`.
"""

import base64
import hashlib
import hmac
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import BillingPayment, UserPlan, utcnow

HOSTS = {"test": "https://test.dodopayments.com", "live": "https://live.dodopayments.com"}

# Keep in step with frontend/src/lib/pricing.ts (a test checks both lists match).
TIER_A = set(("US CA GB IE FR DE NL BE LU DK SE NO FI IS CH LI AT IT ES PT GR MT CY SI EE LV LT CZ SK PL HR HU "
              "RO AU NZ JP KR SG HK MO TW IL AE SA QA KW BH OM BN UY CL PA AD MC SM").split())
TIER_B = set(("CN BR MX AR TR RU BG RS MY TH ZA CO PE CR DO EC KZ AZ AM GE AL MK ME BA BY BW NA MU JM GT PY "
              "ID IQ LY DZ MV FJ GA GQ XK MD SR GY BZ TM").split())
ALL_COUNTRIES = set((Path(__file__).parent / "seeds" / "country_codes.txt").read_text().split())  # Dodo's list


@dataclass(frozen=True)
class Pass:
    key: str  # month | quarter
    days: int
    cents: dict[str, int]  # tier -> price in US cents


PASSES = {
    "month": Pass("month", 30, {"A": 900, "B": 500, "C": 300}),
    "quarter": Pass("quarter", 90, {"A": 1900, "B": 1100, "C": 600}),
}


def tier_for(country: str) -> str:
    c = (country or "").upper()
    return "A" if c in TIER_A else "B" if c in TIER_B else "C" if c else "A"


def product_ids(settings: Settings) -> dict[str, str]:
    """pass key -> Dodo product id, for the passes that are configured."""
    pairs = {"month": settings.dodo_product_month, "quarter": settings.dodo_product_quarter}
    return {k: v for k, v in pairs.items() if v}


def enabled(settings: Settings) -> bool:
    return bool(settings.dodo_api_key and settings.dodo_webhook_secret and product_ids(settings))


# -- granting and refunding -----------------------------------------------------------------------


def grant_days(session: Session, user_id: str, days: int, source: str, now: datetime | None = None) -> UserPlan:
    """Add `days` of Pro, after any time left on a current pass."""
    now = now or utcnow()
    row = session.get(UserPlan, user_id)
    start = row.period_end if row is not None and row.period_end and row.period_end > now else now
    row = row or UserPlan(user_id=user_id, created_at=now)
    row.plan, row.source, row.updated_at = "pro", source, now
    row.period_end = start + timedelta(days=days)
    session.add(row)
    return row


def take_back_days(session: Session, user_id: str, days: int, now: datetime | None = None) -> None:
    """A refund: shorten the pass by the days it bought (Pro ends now if nothing is left)."""
    now = now or utcnow()
    row = session.get(UserPlan, user_id)
    if row is None or row.period_end is None:
        return
    row.period_end = max(now, row.period_end - timedelta(days=days))
    row.updated_at = now


# -- webhook signatures (Standard Webhooks, as Dodo signs them) ------------------------------------


class BadSignature(Exception):
    pass


def verify_signature(secret: str, body: bytes, headers: dict[str, str], now: float | None = None,
                     tolerance: int = 300) -> None:
    """Check webhook-id / webhook-timestamp / webhook-signature against the shared secret. The
    secret is base64 (optionally "whsec_"-prefixed); signatures are "v1,<base64 HMAC-SHA256>" of
    "<id>.<timestamp>.<body>", space-separated when there are several."""
    msg_id, ts, sigs = (headers.get(h, "") for h in ("webhook-id", "webhook-timestamp", "webhook-signature"))
    if not (msg_id and ts and sigs):
        raise BadSignature("missing webhook headers")
    try:
        sent = int(ts)
    except ValueError as exc:
        raise BadSignature("bad timestamp") from exc
    if abs((now or time.time()) - sent) > tolerance:
        raise BadSignature("timestamp too old or too new")
    raw = secret.removeprefix("whsec_")
    try:
        key = base64.b64decode(raw)
    except ValueError as exc:
        raise BadSignature("webhook secret isn't base64") from exc
    expected = base64.b64encode(hmac.new(key, f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()).decode()
    for part in sigs.split():
        version, _, sig = part.partition(",")
        if version == "v1" and hmac.compare_digest(sig, expected):
            return
    raise BadSignature("no matching signature")


def sign(secret: str, msg_id: str, ts: int, body: bytes) -> str:
    """The signature Dodo would send (for tests)."""
    key = base64.b64decode(secret.removeprefix("whsec_"))
    return "v1," + base64.b64encode(hmac.new(key, f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()).decode()


# -- events ------------------------------------------------------------------------------------------


def handle_event(session: Session, settings: Settings, event: dict) -> str:
    """Apply one webhook event. Returns what happened, for the log."""
    kind, data = event.get("type"), event.get("data") or {}
    pid = data.get("payment_id")
    if kind == "payment.succeeded" and pid:
        if session.get(BillingPayment, pid) is not None:
            return "already granted"
        by_product = {v: k for k, v in product_ids(settings).items()}
        product = next((c.get("product_id") for c in data.get("product_cart") or [] if c.get("product_id") in by_product), None)
        user_id = (data.get("metadata") or {}).get("user_id")
        if product is None or not user_id:
            return "ignored: not a Landfall pass"
        p = PASSES[by_product[product]]
        now = utcnow()
        session.add(BillingPayment(payment_id=pid, user_id=str(user_id), product_id=product, days=p.days,
                                   amount=data.get("total_amount"), currency=data.get("currency"),
                                   created_at=now, updated_at=now))
        grant_days(session, str(user_id), p.days, "dodo", now)
        session.commit()
        return f"granted {p.days} days"
    if kind == "refund.succeeded" and pid:
        pay = session.get(BillingPayment, pid)
        if pay is None or pay.status == "refunded":
            return "nothing to refund"
        pay.status, pay.updated_at = "refunded", utcnow()
        if pay.user_id:
            take_back_days(session, pay.user_id, pay.days)
        session.commit()
        return f"took back {pay.days} days"
    return f"ignored {kind}"


# -- calls to Dodo -----------------------------------------------------------------------------------


def client(settings: Settings) -> httpx.Client:
    return httpx.Client(base_url=HOSTS["live" if settings.dodo_env == "live" else "test"], timeout=20,
                        headers={"Authorization": f"Bearer {settings.dodo_api_key}"})


def create_checkout(http: httpx.Client, settings: Settings, pass_key: str, user_id: str, email: str, name: str,
                    country: str) -> str:
    """A hosted checkout for one pass; returns the URL to send the buyer to (valid once, 24h)."""
    body: dict = {
        "product_cart": [{"product_id": product_ids(settings)[pass_key], "quantity": 1}],
        "customer": {"email": email, **({"name": name} if name else {})},
        "return_url": f"{settings.site_url}/pricing?checkout=done",
        "metadata": {"user_id": user_id, "pass": pass_key},
    }
    if len(country) == 2 and country.upper() in ALL_COUNTRIES:
        body["billing_address"] = {"country": country.upper()}  # picks the country price
    r = http.post("/checkouts", json=body)
    r.raise_for_status()
    return r.json()["checkout_url"]


def sync_prices(http: httpx.Client, settings: Settings, dry_run: bool = False) -> list[str]:
    """Make each product's country prices match the pricing page: base price = tier A (set in the
    dashboard), plus one localized USD price per tier B and C country."""
    log = []
    for key, product in product_ids(settings).items():
        p = PASSES[key]
        # Only codes Dodo accepts (Kosovo, XK, isn't one: it falls back to the base price).
        want = {c: p.cents["B"] for c in TIER_B & ALL_COUNTRIES} | {c: p.cents["C"] for c in ALL_COUNTRIES - TIER_A - TIER_B}
        if not dry_run:
            http.patch(f"/products/{product}", json={"pricing_mode": "by_country"}).raise_for_status()
            have = {x["country_code"]: x for x in http.get(f"/products/{product}/localized-prices").json()["items"]
                    if x.get("country_code")}
        else:
            have = {}
        made = changed = 0
        for country, cents in sorted(want.items()):
            cur = have.get(country)
            if cur and cur["amount"] == cents and cur["currency"] == "USD":
                continue
            if not dry_run:
                if cur:
                    http.patch(f"/products/{product}/localized-prices/{cur['id']}",
                               json={"amount": cents, "currency": "USD"}).raise_for_status()
                else:
                    http.post(f"/products/{product}/localized-prices",
                              json={"amount": cents, "currency": "USD", "country_code": country}).raise_for_status()
            made += cur is None
            changed += cur is not None
        log.append(f"{key}: {len(want)} country prices ({made} added, {changed} updated); base price should be "
                   f"${p.cents['A'] / 100:.0f} for tier A")
    return log
