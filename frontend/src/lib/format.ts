import type { Filters } from "./api";

const regionNames = new Intl.DisplayNames(["en-GB"], { type: "region" });

export function countryName(code: string): string {
  try {
    return regionNames.of(code) ?? code;
  } catch {
    return code;
  }
}

const numberFmt = new Intl.NumberFormat("en-GB");
export const formatNumber = (n: number) => numberFmt.format(n);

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
  return {
    q: one(sp.q).trim().slice(0, 100),
    country: one(sp.country).trim().toUpperCase().slice(0, 2),
    route: one(sp.route).trim(),
    page: Number.isFinite(page) && page > 0 ? page : 1,
  };
}

/** Query string for the given filters, omitting defaults so URLs stay short and shareable. */
export function filtersToQuery(f: Partial<Filters>): string {
  const params = new URLSearchParams();
  if (f.q) params.set("q", f.q);
  if (f.country) params.set("country", f.country);
  if (f.route) params.set("route", f.route);
  if (f.page && f.page > 1) params.set("page", String(f.page));
  const s = params.toString();
  return s ? `?${s}` : "";
}

/** YYYY-MM-DD for `days` ago (UTC). Request-time only: call after `connection()` on the server. */
export function isoDateDaysAgo(days: number): string {
  return new Date(Date.now() - days * 24 * 3600 * 1000).toISOString().slice(0, 10);
}
