// Typed client for the FastAPI backend. Used from server components only, so the API URL
// never has to be exposed to the browser.

import { cache } from "react";

export const API_URL = (process.env.API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
// The website's own API key (server-only; the API's FRONTEND_API_KEY). Sent as ?_k= so the API's
// CDN caches responses per key: see the backend's app/api/access.py.
const SITE_KEY = process.env.API_KEY ?? "";

/** Rows in a CSV download on Free (and signed out); Pro gets the API's full 10,000. */
export const FREE_CSV_ROWS = 500;

/** An API URL with the website's key, for server-side fetches. */
export function apiHref(path: string): string {
  if (!SITE_KEY) return API_URL + path;
  return API_URL + path + (path.includes("?") ? "&" : "?") + "_k=" + encodeURIComponent(SITE_KEY);
}

export type Licence = {
  visa_route: string;
  tier: string | null;
  rating: string | null;
  status: "active" | "removed";
  first_seen: string;
  removed_at: string | null;
};

/** USCIS H-1B decisions in one fiscal year (October to September). */
export type USVolume = {
  year: number;
  approvals_new: number; // new-employment approvals (first-time H-1B hires)
  approvals_total: number; // every approval category
  denials_total: number;
};

/** Tech segments (canonical_companies.tech_segment). */
export type Segment = "software" | "hardware" | "it_services" | "fintech";
/** The tech filter: "" = any industry, "tech" = every tech company, or one segment. */
export type TechFilter = "" | "tech" | Segment;

/** A canonical company: one employer merged across every source. */
export type CompanySummary = {
  id: number;
  name: string;
  hq_country: string | null;
  hq_region: string | null;
  is_tech: boolean;
  segment: Segment | null;
  sector: string | null;
  lists: string[]; // "sp500" | "tech"
  status: "active" | "inactive";
  countries: string[]; // where it can sponsor now
  locations: string[];
  routes: string[];
  us: USVolume | null; // in the page's us_year
  careers_url: string | null;
  open_roles: number;
};

export type CompanyListPage = {
  items: CompanySummary[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
  us_year: number | null;
};

export type CountryPresence = {
  country: string;
  source: string; // uk_register | nl_ind | dk_siri | us_uscis
  can_sponsor: boolean;
  routes: string[];
  ratings: string[];
  locations: string[];
  registration_ids: string[];
  records: number | null;
  active_records: number | null;
  source_url: string | null;
  last_updated: string;
};

export type RegisterRecord = {
  id: number;
  source: string;
  country: string;
  name: string;
  city: string | null;
  region: string | null;
  registration_id: string | null;
  status: "active" | "removed";
  source_url: string;
  first_seen: string;
  last_seen: string;
  removed_at: string | null;
  licences: Licence[];
};

export type CompanyDetail = {
  id: number;
  name: string;
  hq_country: string | null;
  hq_region: string | null;
  is_tech: boolean;
  segment: Segment | null;
  sector: string | null;
  ticker: string | null;
  website: string | null;
  careers_url: string | null;
  lists: string[];
  aliases: string[];
  status: "active" | "inactive";
  countries: CountryPresence[];
  us: {
    latest: USVolume | null;
    years: USVolume[];
    petitioners: { name: string; state: string | null; city: string | null }[];
    source_url: string;
    last_updated: string | null;
  } | null;
  records: RegisterRecord[];
  records_total: number;
  open_roles: number;
};

type StatusCounts = { active: number; removed: number; total: number };

export type Stats = {
  companies: StatusCounts;
  licences: StatusCounts;
  by_country: (StatusCounts & { country: string })[];
  by_visa_route: { country: string; visa_route: string; companies: number }[];
};

/** How fresh one register is (GET /sources, cacheable). */
export type Source = {
  source: string;
  country: string;
  display_name: string;
  homepage_url: string;
  published_at: string | null; // the register file's own date, when the source gives one
  checked_at: string | null; // last successful fetch
};

/** Well-known companies that sponsor now, by tech segment and by sector (GET /sectors). */
export type Sectors = {
  tech: number;
  segments: { key: Segment; count: number }[];
  sectors: { key: string; count: number }[];
};

/** One country where a company newly appeared on the sponsor register. */
export type NewEntry = {
  country: string;
  status: "new" | "returning"; // returning: listed before, dropped, now back
  added_at: string;
  routes: string[];
};

export type NewSponsor = {
  id: number;
  name: string;
  hq_country: string | null;
  is_tech: boolean;
  segment: Segment | null;
  lists: string[];
  countries: string[]; // where it can sponsor now
  added: NewEntry[]; // latest first
  careers_url: string | null;
};

/** Employers newly licensed to sponsor on a register (GET /new-sponsors, cacheable). */
export type NewSponsors = {
  since: string;
  days: number;
  country: string | null;
  total: number;
  by_country: Record<string, number>;
  notable: NewSponsor[];
  others: NewSponsor[];
  others_total: number;
  limit: number;
};

/** An open role on a company's own public job board (GET /jobs). Apply at `url`. */
export type Job = {
  id: number;
  title: string;
  department: string | null;
  location: string;
  countries: string[];
  workplace: "onsite" | "hybrid" | "remote" | null;
  url: string;
  posted_at: string | null;
  first_seen: string; // when we first saw it ("new since your last visit")
  role_type: string | null; // see lib/roles.ts
  level: string | null;
  salary: { min: number | null; max: number | null; currency: string | null; interval: string | null } | null;
  sponsorship: "offered" | "not_offered" | "unclear" | null; // what the posting says
  sponsorship_note: string | null; // the sentence that says it
  relocation: boolean;
  licensed_in: string[]; // of the role's countries, where the company is licensed to sponsor now
  company: { id: number; name: string; is_tech: boolean; segment: Segment | null };
};

/** One role with the start of its posting (GET /jobs/{id}). */
export type JobDetail = Job & { description: string | null; last_seen: string };

export type JobsPage = {
  items: Job[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
  countries: Record<string, number>;
  totals: Partial<Record<JobSponsorship, number>>; // per sponsorship view, under the other filters
  employers: number; // distinct companies among the matches
};

/** A role the signed-in user saved, with where they are in applying (GET /me/saved). */
export type SavedJob = {
  id: number;
  job_id: number | null; // null once the role is filled and left its board
  open: boolean;
  company_id: number | null;
  title: string;
  company_name: string;
  location: string;
  countries: string[];
  url: string;
  sponsorship: Job["sponsorship"];
  status: SavedStatus;
  notes: string | null;
  applied_at: string | null;
  created_at: string;
  updated_at: string;
};

export type SavedStatus = "saved" | "applied" | "interviewing" | "offer" | "rejected";

export type Marks = { saved: Record<string, SavedJob>; hidden: number[]; watched: number[] };

/** A saved /jobs search (GET /me/alerts). `new`: roles first seen since the user last looked. */
export type AlertFilters = {
  q: string | null;
  country: string | null;
  segment: Segment | "tech" | null;
  sponsorship: JobSponsorship;
  remote: boolean;
  relocation: boolean;
  role_type?: string | null;
  level?: string | null;
};
export type Alert = AlertFilters & {
  id: number;
  label: string;
  email: "daily" | "weekly" | "off";
  token: string; // private RSS feed
  new: number;
  seen_at: string;
  created_at: string;
};
type InboxGroup = { new: number; items: Job[] };
export type Inbox = {
  new: number;
  alerts: (InboxGroup & { alert: Alert })[];
  companies: (InboxGroup & { company: Job["company"]; seen_at: string })[];
};

/** A role the user marked "Not interested" (GET /me/hidden). */
export type HiddenJob = { job_id: number; title: string; company_id: number; company_name: string };

export type WatchedCompany = {
  id: number;
  name: string;
  segment: Segment | null;
  countries: string[];
  open_roles: number;
  watched_at: string;
};

/** A sponsoring tech company that lists roles only on its own careers site (GET /jobs/elsewhere). */
export type CareersSite = {
  id: number;
  name: string;
  segment: Segment | null;
  careers_url: string;
  countries: string[];
  us_hires: number | null;
};

/** likely: licensed to sponsor there and the posting doesn't say no; offered: the posting says yes. */
export type JobSponsorship = "likely" | "offered" | "any";

export type JobFilters = {
  q: string;
  country: string; // "" = all four
  tech: TechFilter; // segment
  sponsorship: JobSponsorship;
  remote: boolean;
  relocation: boolean;
  company: number | null;
  job: number | null; // the role shown in the preview pane
  page: number;
  since: string; // ISO time: only roles first seen after it ("" = any time)
  role: string; // role type key ("" = any), see lib/roles.ts
  level: string; // level key ("" = any)
};

export class ApiError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
  }
}

type Params = Record<string, string | number | string[] | undefined>;

function apiUrl(path: string, params: Params = {}): URL {
  const url = new URL(apiHref(path));
  for (const [k, v] of Object.entries(params)) {
    for (const one of Array.isArray(v) ? v : [v]) {
      if (one !== undefined && one !== "") url.searchParams.append(k, String(one));
    }
  }
  return url;
}

async function get<T>(path: string, params: Params = {}): Promise<T> {
  const url = apiUrl(path, params);
  let res: Response;
  try {
    res = await fetch(url, { cache: "no-store" });
  } catch {
    throw new ApiError(`Could not reach the API at ${API_URL}. Is the backend running?`);
  }
  if (!res.ok) throw new ApiError(`The API returned ${res.status} for ${path}.`, res.status);
  return (await res.json()) as T;
}

export type Sort = "relevance" | "name" | "us_approvals" | "roles";

export type Filters = {
  q: string;
  all: boolean; // every employer, not just well-known companies (a search always covers everyone)
  countries: string[]; // sponsors in all of these
  route: string;
  tech: TechFilter;
  sector: string; // e.g. "Health Care" (well-known companies only)
  sp500: boolean;
  minUs: number; // 0 = any
  sort: Sort;
  page: number;
};

export const PAGE_SIZE = 25;

/** Most rows the CSV export returns (the API's cap). */
export const MAX_EXPORT = 10_000;

/** The directory filters as API query parameters (shared by the list and the CSV export). */
function companyParams(f: Filters): Params {
  return {
    q: f.q,
    scope: f.q || f.all ? "all" : "notable",
    country: f.countries,
    visa_route: f.route,
    segment: f.tech || undefined,
    sector: f.sector || undefined,
    list: f.sp500 ? "sp500" : undefined,
    min_us_approvals: f.minUs > 0 ? f.minUs : undefined,
    sort: f.sort === "relevance" ? undefined : f.sort,
  };
}

/** The filtered list as CSV, straight from the API (fetch it server-side; see app/export.csv). */
export async function fetchCompaniesCsv(f: Filters, rows = FREE_CSV_ROWS): Promise<Response> {
  return fetch(apiUrl("/companies.csv", { ...companyParams(f), limit: rows }), { cache: "no-store" });
}

export const api = {
  companies: (f: Filters, pageSize = PAGE_SIZE) =>
    get<CompanyListPage>("/companies", { ...companyParams(f), page: f.page, page_size: pageSize }),
  // How many companies can sponsor somewhere now, all employers and well-known ones, plus the
  // latest US fiscal year (us_year). Two tiny requests, shared within a render.
  overview: cache(() => get<CompanyListPage>("/companies", { page_size: 1 })),
  notableTotal: cache(async () => (await get<CompanyListPage>("/companies", { page_size: 1, scope: "notable" })).total),
  // Search-as-you-type: the best few matches (well-known companies first).
  suggest: (q: string) => get<CompanyListPage>("/companies", { q, page_size: 6 }),
  // cache(): generateMetadata and the page share one request for the same company.
  company: cache((id: string) => get<CompanyDetail>(`/companies/${encodeURIComponent(id)}`)),
  stats: cache(() => get<Stats>("/stats")), // shared by header + filters within one request
  sources: () => get<Source[]>("/sources"),
  sectors: cache(() => get<Sectors>("/sectors")),
  jobs: (f: JobFilters, pageSize = 25, onePerCompany = false) =>
    get<JobsPage>("/jobs", {
      one_per_company: onePerCompany ? "true" : undefined,
      q: f.q,
      country: f.country,
      segment: f.tech || undefined,
      company: f.company ?? undefined,
      sponsorship: f.sponsorship === "likely" ? undefined : f.sponsorship,
      remote: f.remote ? "true" : undefined,
      relocation: f.relocation ? "true" : undefined,
      since: f.since || undefined,
      role_type: f.role && f.role !== "all" ? f.role : undefined,
      level: f.level && f.level !== "all" ? f.level : undefined,
      page: f.page,
      page_size: pageSize,
    }),
  jobsElsewhere: (country: string, tech: TechFilter) =>
    get<CareersSite[]>("/jobs/elsewhere", { country, segment: tech || undefined }),
  sitemapCompanies: () => get<{ id: number; name: string; updated_at: string }[]>("/sitemap/companies"),
  sitemapJobs: () => get<{ id: number; title: string; company: string; last_seen: string }[]>("/sitemap/jobs"),
  // cache(): generateMetadata and the page share one request.
  job: cache((id: string) => get<JobDetail>(`/jobs/${encodeURIComponent(id)}`)),
  newSponsors: (days: number, country = "", limit = 100) =>
    get<NewSponsors>("/new-sponsors", { days, country, limit }),
};
