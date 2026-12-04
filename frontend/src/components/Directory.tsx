"use client";

import { useRouter } from "next/navigation";
import { useRef, useTransition } from "react";

import type { Filters, Sectors, Sort, Stats, TechFilter } from "@/lib/api";
import { COUNTRIES, countryName, directoryHref, formatNumber, MIN_US_OPTIONS, SEGMENTS, segmentLabel } from "@/lib/format";
import { routeInfo } from "@/lib/routes";

/** URL-driven filters: every change replaces the query string (shareable, back-button friendly). */
function useFilterNav(filters: Filters) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const go = (next: Partial<Filters>) =>
    startTransition(() =>
      router.replace(directoryHref({ ...filters, ...next, page: next.page ?? 1 }), { scroll: false }),
    );
  return { go, pending };
}

// -- hero: where do you want to work? ---------------------------------------------------------------

export function CountryChips({ filters }: { filters: Filters }) {
  const { go, pending } = useFilterNav(filters);
  const toggle = (code: string) =>
    go({
      countries: filters.countries.includes(code)
        ? filters.countries.filter((c) => c !== code)
        : [...filters.countries, code],
    });
  return (
    <fieldset className="flex flex-wrap items-center gap-2" aria-busy={pending}>
      <legend className="sr-only">Sponsors in (pick several for companies that sponsor in all of them)</legend>
      {COUNTRIES.map((c) => {
        const on = filters.countries.includes(c.code);
        return (
          <button
            key={c.code}
            type="button"
            aria-pressed={on}
            onClick={() => toggle(c.code)}
            className={`h-10 rounded-full border px-4 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 ${
              on
                ? "border-fg bg-fg text-bg"
                : "border-border bg-surface text-fg hover:border-fg/40"
            }`}
          >
            {countryName(c.code)}
          </button>
        );
      })}
      {filters.countries.length > 1 && (
        <span className="text-sm text-muted">Companies that sponsor in all of them</span>
      )}
    </fieldset>
  );
}

// -- hero: which kind of company? (tech first) ----------------------------------------------------------

export function TechChips({ filters, sectors }: { filters: Filters; sectors: Sectors | null }) {
  const { go, pending } = useFilterNav(filters);
  const count = (key: TechFilter) =>
    key === "tech" ? sectors?.tech : sectors?.segments.find((s) => s.key === key)?.count;
  const options: { key: TechFilter; label: string }[] = [
    { key: "tech", label: "All tech" },
    ...SEGMENTS.map((s) => ({ key: s.key as TechFilter, label: s.short })),
  ];
  return (
    <fieldset className="flex flex-wrap items-center gap-2" aria-busy={pending}>
      <legend className="sr-only">Tech companies</legend>
      {options.map((o) => {
        const on = filters.tech === o.key;
        const n = count(o.key);
        return (
          <button
            key={o.key}
            type="button"
            aria-pressed={on}
            // Picking a tech filter shows well-known companies: small register employers have no sector.
            onClick={() => go({ tech: on ? "" : o.key, all: on ? filters.all : false })}
            className={`h-9 rounded-full px-3.5 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 ${
              on ? "bg-accent font-medium text-accent-fg" : "bg-accent/10 text-fg hover:bg-accent/15"
            }`}
          >
            {o.label}
            {n !== undefined && <span className="ml-1.5 tabular-nums opacity-70">{formatNumber(n)}</span>}
          </button>
        );
      })}
    </fieldset>
  );
}

// -- results toolbar ---------------------------------------------------------------------------------

const SORT_LABELS: Record<Sort, string> = {
  relevance: "Best match",
  name: "Name A–Z",
  us_approvals: "Most US hires",
  roles: "Most open roles",
};

type ToolbarProps = {
  filters: Filters;
  stats: Stats;
  sectors: Sectors | null;
  usYear: number | null;
  totals: { all: number | null; notable: number | null };
};

export function ResultsToolbar({ filters, stats, sectors, usYear, totals }: ToolbarProps) {
  const { go, pending } = useFilterNav(filters);
  const sheet = useRef<HTMLDialogElement>(null);
  const fy = usYear ? `FY${usYear}` : "latest year";

  const chips: { label: string; clear: Partial<Filters> }[] = [];
  if (filters.q) chips.push({ label: `“${filters.q}”`, clear: { q: "" } });
  if (filters.route) chips.push({ label: filters.route, clear: { route: "" } });
  if (filters.tech) chips.push({ label: filters.tech === "tech" ? "Tech" : segmentLabel(filters.tech) ?? "Tech", clear: { tech: "" } });
  if (filters.sector) chips.push({ label: filters.sector, clear: { sector: "" } });
  if (filters.sp500) chips.push({ label: "S&P 500", clear: { sp500: false } });
  if (filters.minUs) chips.push({ label: `${formatNumber(filters.minUs)}+ US hires`, clear: { minUs: 0 } });
  const sheetCount = [filters.route, filters.sector, filters.sp500, filters.minUs, filters.sort !== "relevance"].filter(Boolean).length;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 sm:gap-3">
        {filters.q ? (
          <p className="text-sm text-muted">Searching every employer on the registers</p>
        ) : (
          <div role="group" aria-label="Which companies" className="inline-flex rounded-full border border-border bg-surface p-1">
            {[
              { all: false, label: "Well-known", wide: "", n: totals.notable },
              { all: true, label: "All", wide: " employers", n: totals.all },
            ].map((o) => (
              <button
                key={o.label}
                type="button"
                aria-pressed={filters.all === o.all}
                onClick={() => go({ all: o.all })}
                className={`rounded-full px-3 py-1.5 text-sm transition-colors sm:px-4 ${
                  filters.all === o.all ? "bg-fg font-medium text-bg" : "text-muted hover:text-fg"
                }`}
              >
                {o.label}
                {o.wide && <span className="hidden sm:inline">{o.wide}</span>}
                {o.n !== null && <span className="ml-1.5 tabular-nums opacity-70">{formatNumber(o.n)}</span>}
              </button>
            ))}
          </div>
        )}
        <div className="flex items-center gap-2">
          {pending && <span className="h-4 w-4 animate-spin rounded-full border-2 border-border border-t-accent" aria-label="Loading" />}
          <button
            type="button"
            onClick={() => sheet.current?.showModal()}
            className="relative inline-flex h-10 w-10 items-center justify-center gap-2 rounded-full border border-border bg-surface text-sm font-medium text-fg transition-colors hover:border-fg/40 sm:w-auto sm:px-4"
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
              <path d="M4 6h16M7 12h10M10 18h4" />
            </svg>
            <span className="sr-only sm:not-sr-only">Filters</span>
            {sheetCount > 0 && (
              <span className="absolute -right-1 -top-1 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-accent px-1.5 text-xs text-accent-fg sm:static">
                {sheetCount}
                <span className="sr-only"> active</span>
              </span>
            )}
          </button>
        </div>
      </div>

      {chips.length > 0 && (
        <ul className="flex flex-wrap items-center gap-2" aria-label="Active filters">
          {chips.map((c) => (
            <li key={c.label}>
              <button
                type="button"
                onClick={() => go(c.clear)}
                className="inline-flex items-center gap-1.5 rounded-full bg-accent/10 py-1 pl-3 pr-2 text-sm text-fg hover:bg-accent/15"
                aria-label={`Remove filter: ${c.label}`}
              >
                {c.label}
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" className="text-muted" aria-hidden="true">
                  <path d="M6 6l12 12M18 6 6 18" />
                </svg>
              </button>
            </li>
          ))}
          <li>
            <button
              type="button"
              onClick={() => go({ q: "", route: "", tech: "", sector: "", sp500: false, minUs: 0, sort: "relevance" })}
              className="px-2 text-sm text-muted underline-offset-4 hover:text-fg hover:underline"
            >
              Clear all
            </button>
          </li>
        </ul>
      )}

      <FiltersSheet ref={sheet} filters={filters} stats={stats} sectors={sectors} fy={fy} go={go} />
    </div>
  );
}

// -- the filters sheet ------------------------------------------------------------------------------

type SheetProps = {
  ref: React.Ref<HTMLDialogElement>;
  filters: Filters;
  stats: Stats;
  sectors: Sectors | null;
  fy: string;
  go: (next: Partial<Filters>) => void;
};

function FiltersSheet({ ref, filters, stats, sectors, fy, go }: SheetProps) {
  // Register routes, narrowed to the chosen countries when any of them has routes.
  const inScope = filters.countries.filter((c) => stats.by_country.some((s) => s.country === c));
  const counts = new Map<string, number>();
  for (const r of stats.by_visa_route) {
    if (inScope.length && !inScope.includes(r.country)) continue;
    counts.set(r.visa_route, (counts.get(r.visa_route) ?? 0) + r.companies);
  }
  const routes = [...counts.entries()].sort((a, b) => b[1] - a[1]);
  const explainer = filters.route ? routeInfo(filters.route)?.text : null;

  return (
    <dialog
      ref={ref}
      aria-labelledby="filters-title"
      onClick={(e) => e.target === e.currentTarget && e.currentTarget.close()} // tap the backdrop
      className="m-auto w-[min(32rem,calc(100%-2rem))] rounded-3xl border border-border bg-surface p-0 text-fg shadow-2xl backdrop:bg-black/30 backdrop:backdrop-blur-[2px] max-sm:mb-0 max-sm:w-full max-sm:max-w-none max-sm:rounded-b-none"
    >
      <div className="flex items-center justify-between border-b border-border px-6 py-4">
        <h2 id="filters-title" className="font-serif text-2xl">Filters</h2>
        <button
          type="button"
          onClick={(e) => e.currentTarget.closest("dialog")?.close()}
          aria-label="Close filters"
          className="inline-flex h-9 w-9 items-center justify-center rounded-full text-muted hover:bg-subtle hover:text-fg"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
            <path d="M6 6l12 12M18 6 6 18" />
          </svg>
        </button>
      </div>

      <div className="max-h-[70vh] space-y-7 overflow-y-auto px-6 py-6">
        <Field label="Visa route" htmlFor="route">
          <select
            id="route"
            value={filters.route}
            onChange={(e) => go({ route: e.target.value })}
            className="h-11 w-full rounded-xl border border-border bg-bg px-3 text-base text-fg sm:text-sm"
          >
            <option value="">Any route</option>
            {routes.map(([route, n]) => (
              <option key={route} value={route}>
                {route} ({formatNumber(n)})
              </option>
            ))}
          </select>
          {explainer && <p className="mt-2 text-sm leading-relaxed text-muted">{explainer}</p>}
        </Field>

        <Field label="Tech">
          <Segmented
            options={[{ key: "" as TechFilter, label: "Any" }, { key: "tech" as TechFilter, label: "All tech" },
              ...SEGMENTS.map((s) => ({ key: s.key as TechFilter, label: s.short }))].map((o) => ({
              label: o.label,
              on: filters.tech === o.key,
              toggle: () => go({ tech: o.key, all: o.key ? false : filters.all }),
            }))}
          />
        </Field>

        <Field label="Other sectors" htmlFor="sector">
          <select
            id="sector"
            value={filters.sector}
            onChange={(e) => go({ sector: e.target.value, all: e.target.value ? false : filters.all })}
            className="h-11 w-full rounded-xl border border-border bg-bg px-3 text-base text-fg sm:text-sm"
          >
            <option value="">Any sector</option>
            {(sectors?.sectors ?? []).map((s) => (
              <option key={s.key} value={s.key}>
                {s.key} ({formatNumber(s.count)})
              </option>
            ))}
          </select>
          <p className="mt-2 text-sm leading-relaxed text-muted">Sectors cover well-known companies (the S&amp;P 500 and our tech list).</p>
        </Field>

        <Field label="Lists">
          <Segmented
            options={[{ label: "S&P 500", on: filters.sp500, toggle: () => go({ sp500: !filters.sp500 }) }]}
          />
        </Field>

        <Field label={`US new H-1B hires in ${fy}`}>
          <Segmented
            options={MIN_US_OPTIONS.map((n) => ({
              label: n === 0 ? "Any" : `${formatNumber(n)}+`,
              on: filters.minUs === n,
              toggle: () => go({ minUs: n }),
            }))}
          />
        </Field>

        <Field label="Sort by">
          <Segmented
            options={(Object.keys(SORT_LABELS) as Sort[]).map((s) => ({
              label: SORT_LABELS[s],
              on: filters.sort === s,
              toggle: () => go({ sort: s }),
            }))}
          />
        </Field>
      </div>

      <div className="flex items-center justify-between gap-3 border-t border-border px-6 py-4">
        <button
          type="button"
          onClick={() => go({ route: "", tech: "", sector: "", sp500: false, minUs: 0, sort: "relevance" })}
          className="text-sm text-muted underline-offset-4 hover:text-fg hover:underline"
        >
          Reset
        </button>
        <button
          type="button"
          onClick={(e) => e.currentTarget.closest("dialog")?.close()}
          className="h-11 rounded-full bg-fg px-6 text-sm font-medium text-bg transition-opacity hover:opacity-90"
        >
          Show results
        </button>
      </div>
    </dialog>
  );
}

function Field({ label, htmlFor, children }: { label: string; htmlFor?: string; children: React.ReactNode }) {
  const Label = htmlFor ? "label" : "p";
  return (
    <div>
      <Label htmlFor={htmlFor} className="mb-2.5 block text-xs font-medium uppercase tracking-[0.12em] text-muted">
        {label}
      </Label>
      {children}
    </div>
  );
}

function Segmented({ options }: { options: { label: string; on: boolean; toggle: () => void }[] }) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((o) => (
        <button
          key={o.label}
          type="button"
          aria-pressed={o.on}
          onClick={o.toggle}
          className={`h-10 rounded-full border px-4 text-sm transition-colors ${
            o.on ? "border-fg bg-fg font-medium text-bg" : "border-border text-fg hover:border-fg/40"
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
