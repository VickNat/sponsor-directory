/** "New since your last visit" on /jobs, for everyone (signed in or not), kept in one cookie:
 * `<since>.<last>` in epoch ms. A visit starts after 30 minutes away; roles first seen after the
 * previous visit's last page view are new for the whole visit. The server reads it to mark rows;
 * the jobs page's client part (JobsMemory) writes it. Not personal data: two timestamps. */
export const VISIT_COOKIE = "landfall_visit";
const GAP = 30 * 60 * 1000;
const ONE_YEAR = 60 * 60 * 24 * 365;

function parse(raw: string | undefined): { since: number; last: number } | null {
  const [since, last] = (raw ?? "").split(".").map(Number);
  return Number.isFinite(since) && Number.isFinite(last) && last > 0 ? { since, last } : null;
}

/** Roles first seen after this (ms) are new, or null on a first visit. */
export function visitSince(raw: string | undefined, now: number): number | null {
  const v = parse(raw);
  if (!v) return null;
  return now - v.last > GAP ? v.last : v.since;
}

/** The cookie after a page view now. */
export function visitCookie(raw: string | undefined, now: number): string {
  const since = visitSince(raw, now) ?? now;
  return `${VISIT_COOKIE}=${since}.${now}; Path=/; Max-Age=${ONE_YEAR}; SameSite=Lax`;
}
