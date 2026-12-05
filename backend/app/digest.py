"""Alert emails: one digest per person with the roles their alerts found since the last email.

    uv run python -m app.cli alerts digest           # dry run: print who'd get what
    uv run python -m app.cli alerts digest --send    # send (needs RESEND_API_KEY + EMAIL_FROM)

An alert is due once a day (email=daily) or a week (weekly) after its last email, or after it was
made. Roles count when first seen since then; "Not interested" roles never do. Each email has a
one-click unsubscribe per alert (List-Unsubscribe, RFC 8058). Resend's free tier (3,000 a month)
covers the early days; sending is off until the site has its own domain.
"""

import html
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from urllib.parse import urlencode

import httpx
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.alerts import _count, _newest, alert_label, new_for_alert
from app.config import Settings
from app.models import JobAlert, UserPlan, utcnow

log = logging.getLogger(__name__)
PERIOD = {"daily": timedelta(hours=20), "weekly": timedelta(days=6, hours=12)}  # slack for cron drift
PER_ALERT = 8


@dataclass
class Section:
    alert: JobAlert
    label: str
    new: int
    items: list[schemas.JobOut]
    since: datetime


@dataclass
class Digest:
    email: str
    sections: list[Section] = field(default_factory=list)

    @property
    def new(self) -> int:
        return sum(s.new for s in self.sections)


def due(a: JobAlert, now: datetime, pro: bool = True) -> bool:
    """Daily emails are Pro: a Free account's daily alert (e.g. a Pro pass that ended) goes weekly."""
    every = "weekly" if a.email == "daily" and not pro else a.email
    return every in PERIOD and now - (a.emailed_at or a.created_at) >= PERIOD[every]


def collect(session: Session, now: datetime | None = None) -> tuple[list[Digest], list[JobAlert]]:
    """Digests to send, and every due alert (sent or not, their clock moves on)."""
    now = now or utcnow()
    emails = dict(session.execute(text("SELECT id, email FROM auth_user")).all())
    digests: dict[str, Digest] = {}
    pro = {r.user_id for r in session.scalars(select(UserPlan))
           if r.plan == "pro" and (r.period_end is None or r.period_end > now)}
    due_alerts = [a for a in session.scalars(select(JobAlert).order_by(JobAlert.user_id, JobAlert.created_at))
                  if due(a, now, a.user_id in pro)]
    for a in due_alerts:
        since = a.emailed_at or a.created_at
        conds = new_for_alert(session, a, since)
        n = _count(session, conds)
        if not n or a.user_id not in emails:
            continue
        d = digests.setdefault(a.user_id, Digest(email=emails[a.user_id]))
        d.sections.append(Section(a, alert_label(a), n, _newest(session, conds, PER_ALERT), since))
    return list(digests.values()), due_alerts


def _jobs_url(site: str, a: JobAlert, since: datetime) -> str:
    p = {"q": a.q, "country": a.country or "all", "tech": ("1" if a.segment == "tech" else a.segment),
         "sponsor": None if a.sponsorship == "likely" else a.sponsorship,
         "remote": "1" if a.remote else None, "relocation": "1" if a.relocation else None,
         "role": a.role_type, "level": a.level,
         "since": since.isoformat(timespec="seconds")}
    return f"{site}/jobs?{urlencode({k: v for k, v in p.items() if v})}"


def _place(j: schemas.JobOut) -> str:
    return j.location or ", ".join(j.countries)


def render(d: Digest, site: str) -> tuple[str, str, str]:
    """(subject, text, html)."""
    subject = f"{d.new} new {'role' if d.new == 1 else 'roles'} for your Landfall alerts"
    text_parts, html_parts = [], []
    for s in d.sections:
        more = _jobs_url(site, s.alert, s.since)
        unsub = f"{site}/alerts/unsubscribe/{s.alert.token}"
        text_parts.append(f"{s.label}: {s.new} new\n" + "".join(
            f"- {j.title}, {j.company.name} ({_place(j)})\n  {j.url}\n" for j in s.items)
            + f"See all: {more}\nStop emails for this alert: {unsub}\n")
        rows = "".join(
            f'<li style="margin:0 0 10px"><a href="{html.escape(j.url)}" style="color:#0f5c4d;font-weight:600">'
            f"{html.escape(j.title)}</a><br><span style=\"color:#6b6b6b\">{html.escape(j.company.name)} · "
            f"{html.escape(_place(j))}</span></li>" for j in s.items)
        html_parts.append(
            f'<h2 style="font-size:16px;margin:24px 0 8px">{html.escape(s.label)} '
            f'<span style="color:#6b6b6b;font-weight:400">· {s.new} new</span></h2>'
            f'<ul style="padding-left:18px;margin:0">{rows}</ul>'
            f'<p style="margin:6px 0 0"><a href="{html.escape(more)}" style="color:#0f5c4d">See all {s.new}</a>'
            f' · <a href="{html.escape(unsub)}" style="color:#6b6b6b">Stop these emails</a></p>')
    footer = f"Manage alerts: {site}/alerts"
    text_body = "\n".join(text_parts) + "\n" + footer + "\n"
    html_body = (
        '<div style="font-family:Inter,Arial,sans-serif;font-size:14px;line-height:1.5;color:#1a1a1a;max-width:560px">'
        f'<p style="font-size:20px;margin:0 0 4px">Landfall</p><p style="color:#6b6b6b;margin:0">{html.escape(subject)}</p>'
        + "".join(html_parts)
        + f'<p style="color:#6b6b6b;margin-top:28px;font-size:12px"><a href="{site}/alerts" style="color:#6b6b6b">Manage your alerts</a>.'
        " Roles come from each company’s own job board; a listing isn’t a promise of sponsorship.</p></div>")
    return subject, text_body, html_body


def send(http: httpx.Client, settings: Settings, d: Digest) -> None:
    subject, text_body, html_body = render(d, settings.site_url)
    first = d.sections[0].alert.token
    r = http.post("https://api.resend.com/emails", headers={"Authorization": f"Bearer {settings.resend_api_key}"},
                  json={"from": settings.email_from, "to": [d.email], "subject": subject, "text": text_body,
                        "html": html_body, "headers": {
                            "List-Unsubscribe": f"<{settings.site_url}/api/alerts/{first}/unsubscribe>",
                            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}})
    r.raise_for_status()


@dataclass
class DigestReport:
    due: int = 0
    emails: int = 0
    sent: int = 0
    failed: int = 0


def run_digest(session: Session, settings: Settings, really_send: bool, http: httpx.Client | None = None,
               now: datetime | None = None) -> DigestReport:
    now = now or utcnow()
    digests, due_alerts = collect(session, now)
    report = DigestReport(due=len(due_alerts), emails=len(digests))
    if not really_send:
        for d in digests:
            subject, text_body, _ = render(d, settings.site_url)
            print(f"--- to {d.email}: {subject}\n{text_body}")
        return report
    if not (settings.resend_api_key and settings.email_from):
        raise RuntimeError("Sending needs RESEND_API_KEY and EMAIL_FROM.")
    owns = http is None
    http = http or httpx.Client(timeout=30)
    failed_users = set()
    try:
        for d in digests:
            try:
                send(http, settings, d)
                report.sent += 1
            except httpx.HTTPError as exc:
                log.warning("digest to user failed: %s", exc)
                report.failed += 1
                failed_users.add(d.sections[0].alert.user_id)
    finally:
        if owns:
            http.close()
    for a in due_alerts:
        if a.user_id not in failed_users:  # a failed send is retried next run with the same roles
            a.emailed_at = now
    session.commit()
    return report
