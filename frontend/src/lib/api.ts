// Typed client for the FastAPI backend. Used from server components only, so the API URL
// never has to be exposed to the browser.

import { cache } from "react";

export const API_URL = (process.env.API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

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

/** A canonical company: one employer merged across every source. */
export type CompanySummary = {
  id: number;
  name: string;
  hq_country: string | null;
  hq_region: string | null;
  is_tech: boolean;
  lists: string[]; // "sp500" | "tech"
  status: "active" | "inactive";
  countries: string[]; // where it can sponsor now
  locations: string[];
  routes: string[];
  us: USVolume | null; // in the page's us_year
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
};

type StatusCounts = { active: number; removed: number; total: number };

export type Stats = {
  companies: StatusCounts;
  licences: StatusCounts;
  by_country: (StatusCounts & { country: string })[];
  by_visa_route: { country: string; visa_route: string; companies: number }[];
};

export type Run = {
  id: number;
  source: string;
  status: "running" | "success" | "failed";
  started_at: string;
  finished_at: string | null;
  rows_fetched: number;
  added: number;
  removed: number;
  error: string | null;
  source_file_url: string | null;
  source_published_at: string | null;
};

export type SourceHealth = {
  source: string;
  country: string;
  display_name: string;
  homepage_url: string;
  healthy: boolean;
  last_run: Run | null;
  last_success: Run | null;
};

export type IngestionHealth = {
  sources: SourceHealth[];
  scheduler: { enabled: boolean; next_refresh_at: string | null };
};

export type Changes = {
  since: string;
  entity: string;
  counts: { added: number; removed: number };
};

export class ApiError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
  }
}

type Params = Record<string, string | number | string[] | undefined>;

async function get<T>(path: string, params: Params = {}): Promise<T> {
  const url = new URL(API_URL + path);
  for (const [k, v] of Object.entries(params)) {
    for (const one of Array.isArray(v) ? v : [v]) {
      if (one !== undefined && one !== "") url.searchParams.append(k, String(one));
    }
  }
  let res: Response;
  try {
    res = await fetch(url, { cache: "no-store" });
  } catch {
    throw new ApiError(`Could not reach the API at ${API_URL}. Is the backend running?`);
  }
  if (!res.ok) throw new ApiError(`The API returned ${res.status} for ${path}.`, res.status);
  return (await res.json()) as T;
}

export type Sort = "relevance" | "name" | "us_approvals";

export type Filters = {
  q: string;
  all: boolean; // every employer, not just well-known companies (a search always covers everyone)
  countries: string[]; // sponsors in all of these
  route: string;
  tech: boolean;
  sp500: boolean;
  minUs: number; // 0 = any
  sort: Sort;
  page: number;
};

export const PAGE_SIZE = 25;

export const api = {
  companies: (f: Filters) =>
    get<CompanyListPage>("/companies", {
      q: f.q,
      scope: f.q || f.all ? "all" : "notable",
      country: f.countries,
      visa_route: f.route,
      is_tech: f.tech ? "true" : undefined,
      list: f.sp500 ? "sp500" : undefined,
      min_us_approvals: f.minUs > 0 ? f.minUs : undefined,
      sort: f.sort === "relevance" ? undefined : f.sort,
      page: f.page,
      page_size: PAGE_SIZE,
    }),
  // How many companies can sponsor somewhere now, all employers and well-known ones, plus the
  // latest US fiscal year (us_year). Two tiny requests, shared within a render.
  overview: cache(() => get<CompanyListPage>("/companies", { page_size: 1 })),
  notableTotal: cache(async () => (await get<CompanyListPage>("/companies", { page_size: 1, scope: "notable" })).total),
  // Search-as-you-type: the best few matches (well-known companies first).
  suggest: (q: string) => get<CompanyListPage>("/companies", { q, page_size: 6 }),
  // cache(): generateMetadata and the page share one request for the same company.
  company: cache((id: string) => get<CompanyDetail>(`/companies/${encodeURIComponent(id)}`)),
  stats: cache(() => get<Stats>("/stats")), // shared by header + filters within one request
  health: () => get<IngestionHealth>("/health/ingestion"),
  // limit=0: only the counts are needed for the header.
  changesSince: (since: string) => get<Changes>("/changes", { since, limit: 0 }),
};
