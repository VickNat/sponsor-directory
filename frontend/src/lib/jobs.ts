import type { Job, JobFilters, JobSponsorship } from "./api";
import { parseTech } from "./format";

export const JOB_COUNTRIES = ["GB", "NL", "DK", "US"];
const SPONSORSHIP: JobSponsorship[] = ["likely", "offered", "any"];

type SP = Record<string, string | string[] | undefined>;

export function parseJobFilters(sp: SP): JobFilters {
  const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";
  const country = one(sp.country).toUpperCase();
  const sponsorship = one(sp.sponsor) as JobSponsorship;
  const company = Number(one(sp.company));
  const page = Number(one(sp.page));
  return {
    q: one(sp.q).trim().slice(0, 100),
    country: JOB_COUNTRIES.includes(country) ? country : "",
    tech: parseTech(one(sp.tech)),
    sponsorship: SPONSORSHIP.includes(sponsorship) ? sponsorship : "likely",
    remote: one(sp.remote) === "1",
    relocation: one(sp.relocation) === "1",
    company: Number.isInteger(company) && company > 0 ? company : null,
    page: Number.isInteger(page) && page > 0 ? page : 1,
  };
}

/** "/jobs?..." for the given filters, omitting defaults so URLs stay short and shareable. */
export function jobsHref(f: Partial<JobFilters>): string {
  const p = new URLSearchParams();
  if (f.q) p.set("q", f.q);
  if (f.country) p.set("country", f.country);
  if (f.tech) p.set("tech", f.tech === "tech" ? "1" : f.tech);
  if (f.sponsorship && f.sponsorship !== "likely") p.set("sponsor", f.sponsorship);
  if (f.remote) p.set("remote", "1");
  if (f.relocation) p.set("relocation", "1");
  if (f.company) p.set("company", String(f.company));
  if (f.page && f.page > 1) p.set("page", String(f.page));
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
