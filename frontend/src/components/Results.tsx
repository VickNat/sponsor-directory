import Link from "next/link";

import { CountryBadges, ListBadges } from "@/components/Badges";
import { ApiError, api, PAGE_SIZE, type CompanySummary, type Filters } from "@/lib/api";
import { countryName, filtersToQuery, formatNumber } from "@/lib/format";

const MAX_ROUTES = 2;

function place(c: CompanySummary): string {
  if (c.locations.length) {
    const more = c.locations.length > 2 ? ` +${c.locations.length - 2}` : "";
    return c.locations.slice(0, 2).join(", ") + more;
  }
  return c.hq_country ? `HQ ${countryName(c.hq_country)}` : "—";
}

export async function Results({ filters }: { filters: Filters }) {
  let data;
  try {
    data = await api.companies(filters);
  } catch (e) {
    return <ErrorPanel message={e instanceof ApiError ? e.message : "Something went wrong."} />;
  }

  if (data.total === 0) {
    return (
      <div className="rounded-lg border border-dashed border-border px-6 py-14 text-center">
        <p className="font-medium text-fg">No sponsoring companies match these filters.</p>
        <p className="mt-1 text-sm text-muted">
          Try a shorter name or another spelling, or remove a country or filter.
        </p>
      </div>
    );
  }

  const first = (data.page - 1) * PAGE_SIZE + 1;
  const last = Math.min(data.page * PAGE_SIZE, data.total);
  const fy = data.us_year ? `FY${data.us_year}` : "latest year";

  return (
    <section aria-labelledby="results-heading">
      <h2 id="results-heading" className="mb-3 text-sm text-muted">
        {data.items.length > 0 ? (
          <>
            Showing <span className="tabular-nums text-fg">{formatNumber(first)}–{formatNumber(last)}</span> of{" "}
            <span className="tabular-nums text-fg">{formatNumber(data.total)}</span> companies
          </>
        ) : (
          <>No results on this page.</>
        )}
      </h2>

      <div className="overflow-hidden rounded-lg border border-border bg-surface">
        <table className="w-full table-fixed border-collapse text-left text-sm">
          <caption className="sr-only">Companies that can sponsor work visas</caption>
          <thead className="border-b border-border bg-subtle text-xs uppercase tracking-wide text-muted">
            <tr>
              <th scope="col" className="px-4 py-2.5 font-medium">Company</th>
              <th scope="col" className="hidden w-[17%] px-4 py-2.5 font-medium lg:table-cell">Location</th>
              <th scope="col" className="w-[30%] px-4 py-2.5 font-medium sm:w-[17%]">Sponsors in</th>
              <th scope="col" className="hidden w-[28%] px-4 py-2.5 font-medium md:table-cell">Visa routes</th>
              <th scope="col" className="hidden w-[13%] px-4 py-2.5 text-right font-medium sm:table-cell" title={`US new-hire H-1B approvals in ${fy}`}>
                US hires <span className="normal-case">{data.us_year ? `FY${String(data.us_year).slice(2)}` : ""}</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {data.items.map((c) => (
              <tr key={c.id} className="align-top hover:bg-subtle/60">
                <td className="px-4 py-3">
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <Link
                      href={`/companies/${c.id}`}
                      className="break-words font-medium text-fg underline-offset-4 hover:text-accent hover:underline"
                    >
                      {c.name}
                    </Link>
                    <ListBadges lists={c.lists} />
                  </div>
                  {/* Narrow screens: the hidden columns move under the name. */}
                  <div className="mt-0.5 text-xs text-muted lg:hidden">
                    {place(c)}
                    {c.us && (
                      <span className="sm:hidden">
                        {" · "}
                        {formatNumber(c.us.approvals_new)} US new hires {fy}
                      </span>
                    )}
                  </div>
                </td>
                <td className="hidden px-4 py-3 text-muted lg:table-cell">{place(c)}</td>
                <td className="px-4 py-3">
                  <CountryBadges countries={c.countries} />
                </td>
                <td className="hidden px-4 py-3 md:table-cell">
                  {c.routes.length ? (
                    <ul className="flex flex-wrap gap-1.5">
                      {c.routes.slice(0, MAX_ROUTES).map((r) => (
                        <li key={r} className="rounded border border-border bg-subtle px-1.5 py-0.5 text-xs text-fg">
                          {r}
                        </li>
                      ))}
                      {c.routes.length > MAX_ROUTES && (
                        <li className="px-1 py-0.5 text-xs text-muted" title={c.routes.slice(MAX_ROUTES).join(", ")}>
                          +{c.routes.length - MAX_ROUTES} more
                        </li>
                      )}
                    </ul>
                  ) : (
                    <span className="text-xs text-muted">{c.countries.includes("US") ? "H-1B (US)" : "—"}</span>
                  )}
                </td>
                <td className="hidden px-4 py-3 text-right tabular-nums sm:table-cell">
                  {c.us ? (
                    <span className={c.us.approvals_new ? "text-fg" : "text-muted"}>{formatNumber(c.us.approvals_new)}</span>
                  ) : (
                    <span className="text-muted">—</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Pagination filters={filters} page={data.page} pages={data.pages} />
    </section>
  );
}

function Pagination({ filters, page, pages }: { filters: Filters; page: number; pages: number }) {
  if (pages <= 1) return null;
  const link = "rounded-md border border-border bg-surface px-3 py-1.5 text-sm text-fg hover:bg-subtle";
  const disabled = "rounded-md border border-border px-3 py-1.5 text-sm text-muted opacity-50";
  return (
    <nav aria-label="Pagination" className="mt-4 flex items-center justify-between gap-3">
      {page > 1 ? (
        <Link href={"/" + filtersToQuery({ ...filters, page: page - 1 })} className={link} scroll={false}>
          ← Previous
        </Link>
      ) : (
        <span className={disabled} aria-disabled="true">← Previous</span>
      )}
      <span className="text-sm tabular-nums text-muted">
        Page {formatNumber(page)} of {formatNumber(pages)}
      </span>
      {page < pages ? (
        <Link href={"/" + filtersToQuery({ ...filters, page: page + 1 })} className={link} scroll={false}>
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
    <div role="alert" className="rounded-lg border border-danger/40 bg-danger/5 px-5 py-4 text-sm">
      <p className="font-medium text-danger">{title}</p>
      <p className="mt-1 text-muted">{message}</p>
    </div>
  );
}

export function ResultsSkeleton() {
  return (
    <div aria-hidden="true">
      <div className="mb-3 h-4 w-56 animate-pulse rounded bg-subtle" />
      <div className="overflow-hidden rounded-lg border border-border bg-surface">
        <div className="h-9 border-b border-border bg-subtle" />
        {Array.from({ length: 8 }).map((_, i) => (
          <div key={i} className="flex gap-4 border-b border-border px-4 py-4 last:border-0">
            <div className="h-4 flex-1 animate-pulse rounded bg-subtle" />
            <div className="hidden h-4 w-32 animate-pulse rounded bg-subtle md:block" />
            <div className="h-4 w-40 animate-pulse rounded bg-subtle" />
          </div>
        ))}
      </div>
    </div>
  );
}
