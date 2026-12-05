import Link from "next/link";

import { CountryBadges, ListBadges } from "@/components/Badges";
import { Monogram } from "@/components/Monogram";
import { RouteChip } from "@/components/RouteInfo";
import { ApiError, api, FREE_CSV_ROWS, PAGE_SIZE, type CompanySummary, type Filters } from "@/lib/api";
import { countryName, directoryHref, filtersToQuery, formatNumber } from "@/lib/format";
import { jobsHref } from "@/lib/jobs";
import { currentPlan } from "@/lib/plan";
import { companyHref } from "@/lib/slug";

const MAX_ROUTES = 2;

function place(c: CompanySummary): string {
  if (c.locations.length) {
    const more = c.locations.length > 2 ? ` +${c.locations.length - 2}` : "";
    return c.locations.slice(0, 2).join(", ") + more;
  }
  return c.hq_country ? `Headquartered in ${countryName(c.hq_country)}` : "";
}

/** Register routes, plus H-1B for US sponsors, capped so a row stays one glance long. */
function shownRoutes(c: CompanySummary): { shown: string[]; more: string[] } {
  const us = c.countries.includes("US");
  const all = [...c.routes, ...(us ? ["H-1B"] : [])];
  const shown = us ? [...c.routes.slice(0, MAX_ROUTES - 1), "H-1B"] : c.routes.slice(0, MAX_ROUTES);
  return { shown, more: all.filter((r) => !shown.includes(r)) };
}

export async function Results({ filters }: { filters: Filters }) {
  const csvRows = (await currentPlan())?.limits.csv_rows ?? FREE_CSV_ROWS;
  let data;
  try {
    data = await api.companies(filters);
  } catch (e) {
    return <ErrorPanel message={e instanceof ApiError ? e.message : "Something went wrong."} />;
  }

  if (data.total === 0) {
    const widen = !filters.q && !filters.all;
    return (
      <div className="rounded-2xl border border-dashed border-border px-6 py-16 text-center">
        <p className="font-serif text-2xl text-fg">No companies match.</p>
        <p className="mx-auto mt-2 max-w-sm text-sm text-muted">
          {widen
            ? "None of the well-known companies fit these filters. Try every employer on the registers."
            : "Try a shorter name or another spelling, or remove a country or filter."}
        </p>
        {widen && (
          <Link
            href={directoryHref({ ...filters, all: true, page: 1 })}
            scroll={false}
            className="mt-5 inline-flex h-10 items-center rounded-full bg-fg px-5 text-sm font-medium text-bg hover:opacity-90"
          >
            Show all employers
          </Link>
        )}
      </div>
    );
  }

  const first = (data.page - 1) * PAGE_SIZE + 1;
  const last = Math.min(data.page * PAGE_SIZE, data.total);
  const fy = data.us_year ? `FY${String(data.us_year).slice(2)}` : "";

  return (
    <section aria-labelledby="results-heading">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 id="results-heading" className="text-sm text-muted">
          {data.items.length > 0 ? (
            <>
              <span className="tabular-nums text-fg">
                {formatNumber(first)}–{formatNumber(last)}
              </span>{" "}
              of <span className="tabular-nums text-fg">{formatNumber(data.total)}</span>{" "}
              {data.total === 1 ? "company" : "companies"}
            </>
          ) : (
            <>No results on this page.</>
          )}
        </h2>
        {/* A plain download, not a client navigation: the route handler answers with a file. */}
        <a
          href={"/export.csv" + filtersToQuery({ ...filters, page: 1 })}
          download
          className="inline-flex items-center gap-1.5 text-sm font-medium text-accent underline-offset-4 hover:underline"
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M12 4v11m0 0-4.5-4.5M12 15l4.5-4.5M5 20h14" />
          </svg>
          Download CSV
          {data.total > csvRows && <span className="font-normal text-muted"> (first {formatNumber(csvRows)})</span>}
        </a>
      </div>

      <div className="overflow-hidden rounded-2xl border border-border bg-surface">
        <div
          aria-hidden="true"
          className="hidden grid-cols-[minmax(0,1fr)_12rem_7.5rem] gap-6 border-b border-border px-6 py-3 text-xs font-medium uppercase tracking-[0.12em] text-muted md:grid"
        >
          <span>Company</span>
          <span>Sponsors in</span>
          <span className="text-right">US hires {fy}</span>
        </div>
        <ol className="divide-y divide-border">
          {data.items.map((c) => {
            const { shown, more } = shownRoutes(c);
            const where = place(c);
            return (
              <li
                key={c.id}
                className="group relative grid gap-3 px-5 py-4 transition-colors hover:bg-subtle/60 sm:px-6 md:grid-cols-[minmax(0,1fr)_12rem_7.5rem] md:items-center md:gap-6"
              >
                <div className="flex min-w-0 gap-4">
                  <span className="hidden pt-0.5 sm:block"><Monogram name={c.name} /></span>
                  <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                    <Link
                      href={companyHref(c.id, c.name)}
                      className="break-words text-[1.05rem] font-semibold text-fg outline-offset-4 after:absolute after:inset-0 after:content-[''] group-hover:text-accent"
                    >
                      {c.name}
                    </Link>
                    <ListBadges lists={c.lists} segment={c.segment} />
                  </div>
                  {(where || c.careers_url || c.open_roles > 0) && (
                    <p className="mt-0.5 text-sm text-muted">
                      {where}
                      {where && c.careers_url && <span aria-hidden="true"> · </span>}
                      {c.careers_url && (
                        // Sits above the row's stretched company link, so it stays clickable.
                        <a
                          href={c.careers_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="relative z-10 font-medium text-accent underline-offset-4 hover:underline"
                        >
                          Careers<span aria-hidden="true"> ↗</span>
                          <span className="sr-only"> at {c.name} (opens in a new tab)</span>
                        </a>
                      )}
                      {c.open_roles > 0 && (
                        <>
                          {(where || c.careers_url) && <span aria-hidden="true"> · </span>}
                          <Link
                            href={jobsHref({ company: c.id, sponsorship: "any", country: "" })}
                            className="relative z-10 font-medium text-accent underline-offset-4 hover:underline"
                          >
                            {formatNumber(c.open_roles)} open {c.open_roles === 1 ? "role" : "roles"}
                            <span className="sr-only"> at {c.name}</span>
                          </Link>
                        </>
                      )}
                    </p>
                  )}
                  {shown.length > 0 && (
                    <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                      {shown.map((r) => (
                        <RouteChip key={r} route={r} />
                      ))}
                      {more.length > 0 && (
                        <span className="px-1 text-xs text-muted" title={more.join(", ")}>
                          +{more.length} more
                        </span>
                      )}
                    </div>
                  )}
                  </div>
                </div>
                <div className="flex items-center justify-between gap-3 md:contents">
                  <CountryBadges countries={c.countries} />
                  <p className="text-right tabular-nums">
                    {c.us && c.us.approvals_new > 0 ? (
                      <>
                        <span className="font-mono text-lg font-medium leading-none text-fg">{formatNumber(c.us.approvals_new)}</span>
                        <span className="ml-1.5 text-xs text-muted md:hidden">US hires {fy}</span>
                      </>
                    ) : (
                      <span className="text-sm text-muted">—</span>
                    )}
                  </p>
                </div>
              </li>
            );
          })}
        </ol>
      </div>

      <Pagination filters={filters} page={data.page} pages={data.pages} />
    </section>
  );
}

function Pagination({ filters, page, pages }: { filters: Filters; page: number; pages: number }) {
  if (pages <= 1) return null;
  const link =
    "inline-flex h-10 items-center rounded-full border border-border bg-surface px-4 text-sm text-fg transition-colors hover:border-fg/40";
  const disabled = "inline-flex h-10 items-center rounded-full px-4 text-sm text-muted opacity-40";
  return (
    <nav aria-label="Pagination" className="mt-6 flex items-center justify-between gap-3">
      {page > 1 ? (
        <Link href={directoryHref({ ...filters, page: page - 1 })} className={link} scroll={false}>
          ← Previous
        </Link>
      ) : (
        <span className={disabled} aria-disabled="true">← Previous</span>
      )}
      <span className="text-sm tabular-nums text-muted">
        Page {formatNumber(page)} of {formatNumber(pages)}
      </span>
      {page < pages ? (
        <Link href={directoryHref({ ...filters, page: page + 1 })} className={link} scroll={false}>
          Next →
        </Link>
      ) : (
        <span className={disabled} aria-disabled="true">Next →</span>
      )}
    </nav>
  );
}

export function ErrorPanel({ message, title = "Couldn’t load the directory" }: { message: string; title?: string }) {
  return (
    <div role="alert" className="rounded-2xl border border-danger/40 bg-danger/5 px-6 py-5 text-sm">
      <p className="font-medium text-danger">{title}</p>
      <p className="mt-1 text-muted">{message}</p>
    </div>
  );
}

export function ResultsSkeleton() {
  return (
    <div aria-hidden="true">
      <div className="mb-3 h-4 w-40 animate-pulse rounded bg-subtle" />
      <div className="overflow-hidden rounded-2xl border border-border bg-surface">
        {Array.from({ length: 8 }).map((_, i) => (
          <div key={i} className="flex items-center gap-6 border-b border-border px-6 py-5 last:border-0">
            <div className="flex-1 space-y-2">
              <div className="h-4 w-48 max-w-full animate-pulse rounded bg-subtle" />
              <div className="h-3 w-28 animate-pulse rounded bg-subtle" />
            </div>
            <div className="hidden h-5 w-32 animate-pulse rounded-full bg-subtle md:block" />
            <div className="h-6 w-14 animate-pulse rounded bg-subtle" />
          </div>
        ))}
      </div>
    </div>
  );
}
