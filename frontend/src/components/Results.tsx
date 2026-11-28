import Link from "next/link";

import { ApiError, api, PAGE_SIZE, type Company, type Filters } from "@/lib/api";
import { countryName, filtersToQuery, formatNumber, sourceLabel } from "@/lib/format";

function location(c: Company): string {
  return [c.city, c.region].filter(Boolean).join(", ") || "—";
}

function ratings(c: Company): string {
  const unique = [...new Set(c.licences.map((l) => l.rating).filter(Boolean))];
  return unique.join(", ") || "—";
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
        <p className="font-medium text-fg">No licensed sponsors match these filters.</p>
        <p className="mt-1 text-sm text-muted">
          Try a shorter name, another spelling, or clear the visa route filter.
        </p>
      </div>
    );
  }

  const first = (data.page - 1) * PAGE_SIZE + 1;
  const last = Math.min(data.page * PAGE_SIZE, data.total);

  return (
    <section aria-labelledby="results-heading">
      <h2 id="results-heading" className="mb-3 text-sm text-muted">
        {data.items.length > 0 ? (
          <>
            Showing <span className="tabular-nums text-fg">{formatNumber(first)}–{formatNumber(last)}</span> of{" "}
            <span className="tabular-nums text-fg">{formatNumber(data.total)}</span> licensed sponsors
          </>
        ) : (
          <>No results on this page.</>
        )}
      </h2>

      <div className="overflow-hidden rounded-lg border border-border bg-surface">
        <table className="w-full table-fixed border-collapse text-left text-sm">
          <caption className="sr-only">Companies licensed to sponsor work visas</caption>
          <thead className="border-b border-border bg-subtle text-xs uppercase tracking-wide text-muted">
            <tr>
              <th scope="col" className="px-4 py-2.5 font-medium">Company</th>
              <th scope="col" className="hidden w-[18%] px-4 py-2.5 font-medium md:table-cell">Location</th>
              <th scope="col" className="hidden w-[14%] px-4 py-2.5 font-medium lg:table-cell">Country</th>
              <th scope="col" className="w-[40%] px-4 py-2.5 font-medium sm:w-[34%] lg:w-[31%]">Visa route</th>
              <th scope="col" className="hidden w-[7%] px-4 py-2.5 font-medium sm:table-cell">Rating</th>
              <th scope="col" className="hidden w-[9%] px-4 py-2.5 font-medium sm:table-cell">Source</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {data.items.map((c) => (
              <tr key={c.id} className="align-top hover:bg-subtle/60">
                <td className="px-4 py-3">
                  <div className="break-words font-medium text-fg">{c.name}</div>
                  {/* Narrow screens: location / country move under the name as their columns hide. */}
                  <div className="mt-0.5 text-xs text-muted lg:hidden">
                    <span className="md:hidden">{location(c)} · </span>
                    {countryName(c.country)}
                  </div>
                </td>
                <td className="hidden px-4 py-3 text-muted md:table-cell">{location(c)}</td>
                <td className="hidden whitespace-nowrap px-4 py-3 text-muted lg:table-cell">{countryName(c.country)}</td>
                <td className="px-4 py-3">
                  <ul className="flex flex-wrap gap-1.5">
                    {c.licences.map((l) => (
                      <li
                        key={l.visa_route}
                        title={[l.tier, l.rating && `rating ${l.rating}`].filter(Boolean).join(" · ")}
                        className="rounded border border-border bg-subtle px-1.5 py-0.5 text-xs text-fg"
                      >
                        {l.visa_route}
                      </li>
                    ))}
                  </ul>
                </td>
                <td className="hidden px-4 py-3 tabular-nums text-muted sm:table-cell">{ratings(c)}</td>
                <td className="hidden px-4 py-3 sm:table-cell">
                  <a
                    href={c.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-xs font-medium text-accent underline-offset-4 hover:underline"
                    title="Official register this listing comes from"
                  >
                    {sourceLabel(c.source_url)}
                    <span aria-hidden="true"> ↗</span>
                    <span className="sr-only"> (opens in a new tab)</span>
                  </a>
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

export function ErrorPanel({ message }: { message: string }) {
  return (
    <div role="alert" className="rounded-lg border border-danger/40 bg-danger/5 px-5 py-4 text-sm">
      <p className="font-medium text-danger">Couldn’t load the directory</p>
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
