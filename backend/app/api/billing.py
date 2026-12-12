"""Buying Pro: a hosted checkout for the signed-in user, and Dodo's webhook (app/billing.py)."""

import json
import logging
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import billing
from app.api.auth import UserDep
from app.api.deps import SessionDep

router = APIRouter(tags=["billing"])
log = logging.getLogger(__name__)


class CheckoutIn(BaseModel):
    pass_key: Literal["month", "quarter"] = Field(alias="pass")
    country: str = Field(default="", max_length=2)  # where the buyer is (for the country price)


@router.post("/me/billing/checkout")
def checkout(body: CheckoutIn, request: Request, user: UserDep, response: Response) -> dict[str, str]:
    """A one-time Dodo checkout for a Pro pass; send the buyer to the returned url."""
    response.headers["Cache-Control"] = "private, no-store"
    settings = request.app.state.settings
    if not billing.enabled(settings) or body.pass_key not in billing.product_ids(settings):
        raise HTTPException(503, "Pro can't be bought yet.")
    try:
        with billing.client(settings) as http:
            url = billing.create_checkout(http, settings, body.pass_key, user.id, user.email, user.name or "", body.country)
    except httpx.HTTPError as exc:
        log.warning("Dodo checkout failed: %s", exc)
        raise HTTPException(502, "The payment page couldn't be opened. Try again in a minute.") from exc
    return {"url": url}


@router.post("/billing/dodo", status_code=204)
async def dodo_webhook(request: Request, session: SessionDep):
    """Dodo's signed events: payment.succeeded grants the pass, refund.succeeded takes it back."""
    settings = request.app.state.settings
    if not settings.dodo_webhook_secret:
        raise HTTPException(503, "webhooks not configured")
    body = await request.body()
    try:
        billing.verify_signature(settings.dodo_webhook_secret, body, {k.lower(): v for k, v in request.headers.items()})
    except billing.BadSignature as exc:
        raise HTTPException(401, f"bad signature: {exc}") from exc
    outcome = billing.handle_event(session, settings, json.loads(body))
    log.info("Dodo webhook %s: %s", request.headers.get("webhook-id"), outcome)
    return Response(status_code=204)
