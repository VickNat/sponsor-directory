import type { Filters, Sort } from "./api";

const regionNames = new Intl.DisplayNames(["en-GB"], { type: "region" });

export function countryName(code: string): string {
  try {
    return regionNames.of(code) ?? code;
  } catch {
    return code;
  }
}

/** Countries the directory covers, in display order, with their short badge label. */
export const COUNTRIES: { code: string; short: string }[] = [
  { code: "GB", short: "UK" },
  { code: "NL", short: "NL" },
  { code: "DK", short: "DK" },
  { code: "US", short: "US" },
];
const SHORT = new Map(COUNTRIES.map((c) => [c.code, c.short]));
export const countryShort = (code: string) => SHORT.get(code) ?? code;
const ORDER = new Map(COUNTRIES.map((c, i) => [c.code, i]));
/** Compare country codes in display order (UK, NL, DK, US), not alphabetically. */
export const byCountryOrder = (a: string, b: string) => (ORDER.get(a) ?? 99) - (ORDER.get(b) ?? 99);

/** Where each kind of signal comes from, for labels and source links. */
export const SOURCE_NAMES: Record<string, string> = {
  uk_register: "Home Office register of licensed sponsors",
  nl_ind: "IND public register of recognised sponsors",
  dk_siri: "SIRI list of Fast-track certified companies",
  us_uscis: "USCIS H-1B Employer Data Hub",
};

/** National company number label for registers that identify companies by number. */
export const REGISTRATION_LABEL: Record<string, string> = { NL: "KvK", DK: "CVR" };

export const LIST_LABELS: Record<string, string> = { sp500: "S&P 500", tech: "Tech" };

/** US new-hire approval thresholds offered by the filter (0 = any). */
export const MIN_US_OPTIONS = [0, 10, 100, 1000];

const SORTS: Sort[] = ["relevance", "name", "us_approvals"];
const SORT_PARAM: Record<Sort, string> = { relevance: "", name: "name", us_approvals: "us" };

const numberFmt = new Intl.NumberFormat("en-GB");
export const formatNumber = (n: number) => numberFmt.format(n);

const compactFmt = new Intl.NumberFormat("en-GB", { notation: "compact", maximumFractionDigits: 1 });
export const formatCompact = (n: number) => compactFmt.format(n);

const dateFmt = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
export const formatDate = (iso: string) => dateFmt.format(new Date(iso));

export function sourceLabel(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "").toUpperCase();
  } catch {
    return "Source";
  }
}

export function parseFilters(sp: Record<string, string | string[] | undefined>): Filters {
  const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";
  const page = Number.parseInt(one(sp.page), 10);
  const minUs = Number.parseInt(one(sp.min_us), 10);
  const known = new Set(COUNTRIES.map((c) => c.code));
  const countries = one(sp.country)
    .toUpperCase()
    .split(",")
    .map((c) => c.trim())
    .filter((c, i, all) => known.has(c) && all.indexOf(c) === i);
  const sortParam = one(sp.sort);
  const sort = SORTS.find((s) => SORT_PARAM[s] === sortParam && sortParam !== "") ?? "relevance";
  return {
    q: one(sp.q).trim().slice(0, 100),
    all: one(sp.all) === "1",
    countries: COUNTRIES.map((c) => c.code).filter((c) => countries.includes(c)), // stable order
    route: one(sp.route).trim(),
    tech: one(sp.tech) === "1",
    sp500: one(sp.sp500) === "1",
    minUs: MIN_US_OPTIONS.includes(minUs) ? minUs : 0,
    sort,
    page: Number.isFinite(page) && page > 0 ? page : 1,
  };
}

/** Query string for the given filters, omitting defaults so URLs stay short and shareable. */
export function filtersToQuery(f: Partial<Filters>): string {
  const params = new URLSearchParams();
  if (f.q) params.set("q", f.q);
  if (f.all) params.set("all", "1");
  if (f.countries?.length) params.set("country", f.countries.join(","));
  if (f.route) params.set("route", f.route);
  if (f.tech) params.set("tech", "1");
  if (f.sp500) params.set("sp500", "1");
  if (f.minUs) params.set("min_us", String(f.minUs));
  if (f.sort && f.sort !== "relevance") params.set("sort", SORT_PARAM[f.sort]);
  if (f.page && f.page > 1) params.set("page", String(f.page));
  const s = params.toString();
  return s ? `?${s}` : "";
}

/** YYYY-MM-DD for `days` ago (UTC). Request-time only: call after `connection()` on the server. */
export function isoDateDaysAgo(days: number): string {
  return new Date(Date.now() - days * 24 * 3600 * 1000).toISOString().slice(0, 10);
}
