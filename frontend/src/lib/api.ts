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

export type Company = {
  id: number;
  name: string;
  city: string | null;
  region: string | null;
  country: string;
  status: "active" | "removed";
  source: string;
  source_url: string;
  first_seen: string;
  last_seen: string;
  removed_at: string | null;
  licences: Licence[];
};

export type CompanyPage = {
  items: Company[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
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

export class ApiError extends Error {}

type Params = Record<string, string | number | undefined>;

async function get<T>(path: string, params: Params = {}): Promise<T> {
  const url = new URL(API_URL + path);
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "") url.searchParams.set(k, String(v));
  }
  let res: Response;
  try {
    res = await fetch(url, { cache: "no-store" });
  } catch {
    throw new ApiError(`Could not reach the API at ${API_URL}. Is the backend running?`);
  }
  if (!res.ok) throw new ApiError(`The API returned ${res.status} for ${path}.`);
  return (await res.json()) as T;
}

export type Filters = { q: string; country: string; route: string; page: number };

export const PAGE_SIZE = 25;

export const api = {
  companies: (f: Filters) =>
    get<CompanyPage>("/companies", {
      q: f.q,
      country: f.country,
      visa_route: f.route,
      page: f.page,
      page_size: PAGE_SIZE,
    }),
  stats: cache(() => get<Stats>("/stats")), // shared by header + filters within one request
  health: () => get<IngestionHealth>("/health/ingestion"),
  // limit=0: only the counts are needed for the header.
  changesSince: (since: string) => get<Changes>("/changes", { since, limit: 0 }),
};
