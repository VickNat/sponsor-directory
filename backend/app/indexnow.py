"""IndexNow: tell Bing (and the other IndexNow engines) about new job pages the day they appear.

The key is public by design: search engines check it against https://landfall.works/<key>.txt
(frontend/public). Job URLs are built exactly like the site's (frontend/src/lib/slug.ts jobHref).
"""

import re
import unicodedata
from datetime import timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CanonicalCompany, Job, utcnow

KEY = "b9b5ce87c66d17c141e25bccb1b5b14e"
ENDPOINT = "https://api.indexnow.org/indexnow"
MAX_SLUG = 60


def slugify(name: str) -> str:
    s = unicodedata.normalize("NFKD", name)
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if len(s) > MAX_SLUG:
        cut = s[:MAX_SLUG]
        s = re.sub(r"-[^-]*$", "", cut) or cut
    return s


def job_path(job_id: int, title: str, company: str) -> str:
    s = slugify(f"{title} {company}")
    return f"/jobs/{job_id}-{s}" if s else f"/jobs/{job_id}"


def new_job_urls(session: Session, site: str, hours: int = 26) -> list[str]:
    since = utcnow() - timedelta(hours=hours)
    rows = session.execute(
        select(Job.id, Job.title, CanonicalCompany.canonical_name).join(CanonicalCompany, CanonicalCompany.id == Job.company_id)
        .where(Job.first_seen >= since)
    ).all()
    return [site + job_path(i, t, n) for i, t, n in rows]


def submit(http: httpx.Client, site: str, urls: list[str]) -> int:
    """Send the URLs in batches (IndexNow takes up to 10,000 per request). Returns how many went."""
    host = site.split("://", 1)[-1].rstrip("/")
    sent = 0
    for i in range(0, len(urls), 10_000):
        batch = urls[i:i + 10_000]
        r = http.post(ENDPOINT, json={"host": host, "key": KEY, "keyLocation": f"{site}/{KEY}.txt", "urlList": batch})
        r.raise_for_status()
        sent += len(batch)
    return sent
