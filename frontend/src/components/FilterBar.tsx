"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useState, useTransition } from "react";

import type { Filters, Stats } from "@/lib/api";
import { countryName, filtersToQuery, formatNumber } from "@/lib/format";

type Props = { filters: Filters; stats: Stats };

const selectClass =
  "h-10 w-full rounded-md border border-border bg-surface px-3 text-sm text-fg focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent";

export function FilterBar({ filters, stats }: Props) {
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

  const routes = useMemo(() => {
    const counts = new Map<string, number>();
    for (const r of stats.by_visa_route) {
      if (filters.country && r.country !== filters.country) continue;
      counts.set(r.visa_route, (counts.get(r.visa_route) ?? 0) + r.companies);
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  }, [stats, filters.country]);

  const hasFilters = Boolean(filters.q || filters.country || filters.route);

  return (
    <form
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        pushQuery(q.trim());
      }}
      className="grid grid-cols-1 gap-3 sm:grid-cols-[minmax(0,1fr)_11rem_15rem]"
    >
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
          placeholder="Search company name, e.g. Deloitte"
          autoComplete="off"
          maxLength={100}
          className="h-10 w-full rounded-md border border-border bg-surface pl-9 pr-9 text-sm text-fg placeholder:text-muted focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent"
        />
        {pending && (
          <span className="absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 animate-spin rounded-full border-2 border-border border-t-accent" aria-label="Loading" />
        )}
      </div>

      <div>
        <label htmlFor="country" className="sr-only">
          Country
        </label>
        <select
          id="country"
          value={filters.country}
          onChange={(e) => {
            const country = e.target.value;
            const routeStillValid =
              !country ||
              stats.by_visa_route.some((r) => r.country === country && r.visa_route === filters.route);
            navigate({ country, route: routeStillValid ? filters.route : "" });
          }}
          className={selectClass}
        >
          <option value="">All countries</option>
          {stats.by_country.map((c) => (
            <option key={c.country} value={c.country}>
              {countryName(c.country)}
            </option>
          ))}
        </select>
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

      {hasFilters && (
        <button
          type="button"
          onClick={() => {
            setQ("");
            setPushedQ("");
            startTransition(() => router.replace(pathname, { scroll: false }));
          }}
          className="justify-self-start text-sm text-muted underline-offset-4 hover:text-fg hover:underline sm:col-span-3"
        >
          Clear filters
        </button>
      )}
    </form>
  );
}
