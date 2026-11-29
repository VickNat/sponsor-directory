"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";

import type { Filters, Sort, Stats } from "@/lib/api";
import { COUNTRIES, countryName, filtersToQuery, formatNumber, MIN_US_OPTIONS } from "@/lib/format";

type Props = { filters: Filters; stats: Stats; usYear: number | null };

const selectBase =
  "rounded-md border border-border bg-surface px-3 text-sm text-fg focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent";
const selectClass = `${selectBase} h-10 w-full`;
const compactSelect = `${selectBase} h-8 max-w-full`;
const toggleClass =
  "h-8 rounded-md border px-2.5 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent";
const toggleOn = "border-accent bg-accent/10 text-fg";
const toggleOff = "border-border bg-surface text-muted hover:text-fg";

const SORT_LABELS: Record<Sort, string> = {
  relevance: "Sort: best match",
  name: "Sort: name A–Z",
  us_approvals: "Sort: most US approvals",
};

export function FilterBar({ filters, stats, usYear }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();
  const [q, setQ] = useState(filters.q);
  // The q we last pushed to the URL, and the URL q we last saw. When the URL changes for any other
  // reason (back button, a shared link), adopt it; our own debounced pushes don't clobber typing.
  const [pushedQ, setPushedQ] = useState(filters.q);
  const [seenQ, setSeenQ] = useState(filters.q);
  if (filters.q !== seenQ) {
    setSeenQ(filters.q);
    if (filters.q !== pushedQ) {
      setQ(filters.q);
      setPushedQ(filters.q);
    }
  }

  function navigate(next: Partial<Filters>) {
    const merged = { ...filters, ...next, page: 1 };
    startTransition(() => router.replace(pathname + filtersToQuery(merged), { scroll: false }));
  }

  function pushQuery(term: string) {
    setPushedQ(term);
    navigate({ q: term });
  }

  // Debounced name search.
  useEffect(() => {
    const term = q.trim();
    // Skip values already in (or on their way to) the URL. Without the pushedQ check, "Clear
    // filters" would re-push q="" merged with the stale filters and resurrect the old route.
    if (term === filters.q || term === pushedQ) return;
    const t = setTimeout(() => pushQuery(term), 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);

  // Register routes (UK/NL/DK), narrowed to the chosen countries when any of them has routes.
  const routeCountries = filters.countries.filter((c) => stats.by_country.some((s) => s.country === c));
  const routeCounts = new Map<string, number>(); // ~30 rows: cheap enough to recompute per render
  for (const r of stats.by_visa_route) {
    if (routeCountries.length && !routeCountries.includes(r.country)) continue;
    routeCounts.set(r.visa_route, (routeCounts.get(r.visa_route) ?? 0) + r.companies);
  }
  const routes = [...routeCounts.entries()].sort((a, b) => b[1] - a[1]);

  function toggleCountry(code: string) {
    const countries = filters.countries.includes(code)
      ? filters.countries.filter((c) => c !== code)
      : [...filters.countries, code];
    const inScope = countries.filter((c) => stats.by_country.some((s) => s.country === c));
    const routeStillValid =
      !filters.route ||
      !inScope.length ||
      stats.by_visa_route.some((r) => inScope.includes(r.country) && r.visa_route === filters.route);
    navigate({ countries, route: routeStillValid ? filters.route : "" });
  }

  const hasFilters = Boolean(
    filters.q || filters.countries.length || filters.route || filters.tech || filters.sp500 || filters.minUs ||
      filters.sort !== "relevance",
  );
  const fy = usYear ? `FY${usYear}` : "the latest fiscal year";

  return (
    <form
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        pushQuery(q.trim());
      }}
      className="space-y-3"
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-[minmax(0,1fr)_15rem]">
        <div className="relative">
          <label htmlFor="q" className="sr-only">
            Search by company name
          </label>
          <svg className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>
          <input
            id="q"
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search a company, e.g. Google or Deloitte"
            autoComplete="off"
            maxLength={100}
            className="h-10 w-full rounded-md border border-border bg-surface pl-9 pr-9 text-sm text-fg placeholder:text-muted focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent"
          />
          {pending && (
            <span className="absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 animate-spin rounded-full border-2 border-border border-t-accent" aria-label="Loading" />
          )}
        </div>
        <div>
          <label htmlFor="route" className="sr-only">
            Visa route
          </label>
          <select
            id="route"
            value={filters.route}
            onChange={(e) => navigate({ route: e.target.value })}
            className={selectClass}
          >
            <option value="">All visa routes</option>
            {routes.map(([route, n]) => (
              <option key={route} value={route}>
                {route} ({formatNumber(n)})
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
        <fieldset className="flex flex-wrap items-center gap-1.5">
          <legend className="sr-only">Sponsors in (pick several for all of them)</legend>
          <span className="mr-1 text-sm text-muted" aria-hidden="true" title="Pick several to find companies that sponsor in all of them">
            Sponsors in
          </span>
          {COUNTRIES.map((c) => {
            const on = filters.countries.includes(c.code);
            return (
              <button
                key={c.code}
                type="button"
                aria-pressed={on}
                title={countryName(c.code)}
                onClick={() => toggleCountry(c.code)}
                className={`${toggleClass} ${on ? toggleOn : toggleOff}`}
              >
                {c.short}
                <span className="sr-only"> ({countryName(c.code)})</span>
              </button>
            );
          })}
        </fieldset>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            aria-pressed={filters.tech}
            onClick={() => navigate({ tech: !filters.tech })}
            className={`${toggleClass} ${filters.tech ? toggleOn : toggleOff}`}
          >
            Tech
          </button>
          <button
            type="button"
            aria-pressed={filters.sp500}
            onClick={() => navigate({ sp500: !filters.sp500 })}
            className={`${toggleClass} ${filters.sp500 ? toggleOn : toggleOff}`}
          >
            S&amp;P 500
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label htmlFor="min_us" className="sr-only">
            Minimum US new-hire H-1B approvals in {fy}
          </label>
          <select
            id="min_us"
            value={filters.minUs}
            onChange={(e) => navigate({ minUs: Number(e.target.value) })}
            className={compactSelect}
            title={`US new-hire H-1B approvals in ${fy}`}
          >
            {MIN_US_OPTIONS.map((n) => (
              <option key={n} value={n}>
                {n === 0 ? "Any US volume" : `${formatNumber(n)}+ US new hires`}
              </option>
            ))}
          </select>
          <label htmlFor="sort" className="sr-only">
            Sort order
          </label>
          <select
            id="sort"
            value={filters.sort}
            onChange={(e) => navigate({ sort: e.target.value as Sort })}
            className={compactSelect}
          >
            {(Object.keys(SORT_LABELS) as Sort[]).map((s) => (
              <option key={s} value={s}>
                {SORT_LABELS[s]}
              </option>
            ))}
          </select>
        </div>

        {hasFilters && (
          <button
            type="button"
            onClick={() => {
              setQ("");
              setPushedQ("");
              startTransition(() => router.replace(pathname, { scroll: false }));
            }}
            className="text-sm text-muted underline-offset-4 hover:text-fg hover:underline"
          >
            Clear filters
          </button>
        )}
      </div>
    </form>
  );
}
