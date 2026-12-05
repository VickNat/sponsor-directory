import type { AlertFilters, Job, JobFilters, JobSponsorship } from "./api";
import { parseTech } from "./format";
import { isLevel, isRole } from "./roles";

export const JOB_COUNTRIES = ["GB", "NL", "DK", "US"];
const SPONSORSHIP: JobSponsorship[] = ["likely", "offered", "any"];

type SP = Record<string, string | string[] | undefined>;

/** Filters from the query string. A missing `country` falls back to the visitor's "Working in"
 * preference (`pref`); `country=all` means every country, whatever the preference. */
export function parseJobFilters(sp: SP, pref = "", forYou: { role: string; level: string } = { role: "", level: "" }): JobFilters {
  const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";
  const raw = one(sp.country).toUpperCase();
  const country = raw === "ALL" ? "" : JOB_COUNTRIES.includes(raw) ? raw : pref;
  const sponsorship = one(sp.sponsor) as JobSponsorship;
  const company = Number(one(sp.company));
  const job = Number(one(sp.job));
  const page = Number(one(sp.page));
  return {
    q: one(sp.q).trim().slice(0, 100),
    country,
    tech: parseTech(one(sp.tech)),
    sponsorship: SPONSORSHIP.includes(sponsorship) ? sponsorship : "likely",
    remote: one(sp.remote) === "1",
    relocation: one(sp.relocation) === "1",
    company: Number.isInteger(company) && company > 0 ? company : null,
    job: Number.isInteger(job) && job > 0 ? job : null,
    page: Number.isInteger(page) && page > 0 ? page : 1,
    since: parseSince(one(sp.since)),
    // Like country: missing = the visitor's "For you" choice; "all" = every role whatever it is.
    role: one(sp.role) === "all" ? "all" : isRole(one(sp.role)) ? one(sp.role) : isRole(forYou.role) ? forYou.role : "",
    level: one(sp.level) === "all" ? "all" : isLevel(one(sp.level)) ? one(sp.level) : isLevel(forYou.level) ? forYou.level : "",
  };
}

/** An ISO time from the URL (alert emails, "new since your last visit"), or "". */
function parseSince(v: string): string {
  const t = Date.parse(v);
  return v && Number.isFinite(t) ? new Date(t).toISOString() : "";
}

/** The alert for a /jobs search. */
export function alertFilters(f: JobFilters): AlertFilters {
  return {
    q: f.q.split(/\s+/).filter(Boolean).join(" ") || null,
    country: f.country || null,
    segment: f.tech || null,
    sponsorship: f.sponsorship,
    remote: f.remote,
    relocation: f.relocation,
    role_type: f.role && f.role !== "all" ? f.role : null,
    level: f.level && f.level !== "all" ? f.level : null,
  };
}

/** /jobs for an alert's search, optionally only what's new since a time. */
export function alertHref(a: AlertFilters, since = ""): string {
  return jobsHref({
    q: a.q ?? "", country: a.country ?? "", tech: (a.segment ?? "") as JobFilters["tech"],
    sponsorship: a.sponsorship, remote: a.remote, relocation: a.relocation, since,
    role: a.role_type ?? "", level: a.level ?? "",
  });
}

/** "/jobs?..." for the given filters. Country: a code, "" = every country (written as
 * country=all), or left out = follow the visitor's preference. */
export function jobsHref(f: Partial<JobFilters>): string {
  const p = new URLSearchParams();
  if (f.q) p.set("q", f.q);
  if (f.country !== undefined) p.set("country", f.country || "all");
  if (f.tech) p.set("tech", f.tech === "tech" ? "1" : f.tech);
  if (f.sponsorship && f.sponsorship !== "likely") p.set("sponsor", f.sponsorship);
  if (f.remote) p.set("remote", "1");
  if (f.relocation) p.set("relocation", "1");
  if (f.company) p.set("company", String(f.company));
  if (f.page && f.page > 1) p.set("page", String(f.page));
  if (f.role) p.set("role", f.role);
  if (f.level) p.set("level", f.level);
  if (f.since) p.set("since", f.since);
  if (f.job) p.set("job", String(f.job));
  const s = p.toString();
  return s ? `/jobs?${s}` : "/jobs";
}

const INTERVAL: Record<string, string> = { year: "yr", month: "mo", week: "wk", day: "day", hour: "hr" };

/** "£90k–£120k / yr", or null when the posting gives no usable range. */
export function formatSalary(s: Job["salary"]): string | null {
  if (!s || (!s.min && !s.max)) return null;
  const fmt = (n: number) => {
    try {
      return new Intl.NumberFormat("en-GB", {
        style: "currency",
        currency: s.currency ?? "USD",
        notation: n >= 10_000 ? "compact" : "standard",
        maximumFractionDigits: n >= 10_000 ? 0 : 2,
      }).format(n);
    } catch {
      return `${s.currency ?? ""} ${n.toLocaleString("en-GB")}`.trim(); // unknown currency code
    }
  };
  const range = s.min && s.max && s.min !== s.max ? `${fmt(s.min)}–${fmt(s.max)}` : fmt((s.min || s.max)!);
  const per = s.interval ? INTERVAL[s.interval] : null;
  return per ? `${range} / ${per}` : range;
}

const DAY = 86_400_000;

/** "Today", "3 days ago", "5 weeks ago", or "" when the board gives no date. */
export function postedAgo(iso: string | null, now = Date.now()): string {
  if (!iso) return "";
  const days = Math.floor((now - new Date(iso).getTime()) / DAY);
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days < 14) return `${days} days ago`;
  if (days < 60) return `${Math.floor(days / 7)} weeks ago`;
  return `${Math.floor(days / 30)} months ago`;
}
