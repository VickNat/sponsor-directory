import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CountryBadges, ListBadges } from "@/components/Badges";
import { ErrorPanel } from "@/components/Results";
import { ThemeToggle } from "@/components/ThemeToggle";
import { USChart } from "@/components/USChart";
import { api, ApiError, type CompanyDetail, type CountryPresence, type RegisterRecord } from "@/lib/api";
import {
  byCountryOrder,
  countryName,
  formatDate,
  formatNumber,
  REGISTRATION_LABEL,
  SOURCE_NAMES,
  sourceLabel,
} from "@/lib/format";

type Props = { params: Promise<{ id: string }> };

const MAX_FILING_NAMES = 6;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  try {
    const c = await api.company(id);
    return {
      title: `${c.name} · Visa Sponsor Directory`,
      description: `Where ${c.name} can sponsor work visas, from official registers and USCIS H-1B data.`,
    };
  } catch {
    return { title: "Company not found · Visa Sponsor Directory" };
  }
}

// The header and footer are a static shell; the company streams in once its id is known.
export default function CompanyPage({ params }: Props) {
  return (
    <div className="mx-auto max-w-6xl px-4 pb-16 pt-8 sm:px-6">
      <header className="mb-6 flex items-center justify-between gap-4">
        <Link href="/" className="text-sm text-muted underline-offset-4 hover:text-fg hover:underline">
          ← Visa Sponsor Directory
        </Link>
        <ThemeToggle />
      </header>

      <Suspense fallback={<CompanySkeleton />}>
        {params.then(({ id }) => (
          <Company id={id} />
        ))}
      </Suspense>

      <footer className="mt-12 border-t border-border pt-4 text-xs text-muted">
        A sponsor directory, not a job board: a listing doesn’t mean the company is hiring. Always confirm a
        company’s status with the official source before relying on it.
      </footer>
    </div>
  );
}

async function Company({ id }: { id: string }) {
  // Marks the request-time rendering as intentional, so generateMetadata's (uncached) fetch can
  // stream with the page instead of blocking it. Inside <Suspense>: the shell stays static.
  await connection();
  if (!/^\d{1,10}$/.test(id)) notFound();
  let c: CompanyDetail;
  try {
    c = await api.company(id);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) notFound();
    return <ErrorPanel title="Couldn’t load this company" message={e instanceof ApiError ? e.message : "Something went wrong."} />;
  }

  const sponsorsIn = [...new Set(c.countries.filter((p) => p.can_sponsor).map((p) => p.country))];
  const hq = c.hq_country
    ? `HQ ${countryName(c.hq_country)}${c.hq_region && c.hq_country === "US" ? ` (${c.hq_region})` : ""}`
    : null;
  const facts = [hq, c.sector, c.ticker && `Ticker ${c.ticker}`].filter(Boolean);

  return (
    <article>
      <section className="mb-8">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <h1 className="text-2xl font-semibold tracking-tight text-fg sm:text-3xl">{c.name}</h1>
          <ListBadges lists={c.lists} />
        </div>
        {facts.length > 0 && <p className="mt-1.5 text-sm text-muted">{facts.join(" · ")}</p>}
        {c.aliases.length > 0 && <p className="mt-1 text-sm text-muted">Also known as {c.aliases.join(", ")}</p>}
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <span className="text-sm text-muted">Sponsors in</span>
          <CountryBadges countries={sponsorsIn} size="md" />
        </div>
        {c.status === "inactive" && (
          <p className="mt-3 text-sm text-muted">
            {c.countries.length
              ? "No current sponsorship signal: its register entries have been removed and it has no US H-1B approvals in the years we track."
              : "We have no sponsorship data for this company: it isn’t on the UK, Dutch or Danish sponsor registers and has no US H-1B approvals in the years we track (FY2019 onwards)."}
          </p>
        )}
        {(c.careers_url || c.website) && (
          <p className="mt-3 flex flex-wrap gap-4 text-sm">
            {c.careers_url && <ExternalLink href={c.careers_url}>Careers page</ExternalLink>}
            {c.website && <ExternalLink href={c.website}>Website</ExternalLink>}
          </p>
        )}
      </section>

      {c.countries.length > 0 && (
        <section aria-labelledby="where-heading" className="mb-8">
          <h2 id="where-heading" className="mb-3 text-lg font-semibold text-fg">What each source says</h2>
          <div className="grid gap-4 md:grid-cols-2">
            {[...c.countries]
              .sort((a, b) => Number(b.can_sponsor) - Number(a.can_sponsor) || byCountryOrder(a.country, b.country))
              .map((p) =>
              p.source === "us_uscis" && c.us ? (
                <USCard key={p.source + p.country} presence={p} us={c.us} />
              ) : (
                <RegisterCard key={p.source + p.country} presence={p} />
              ),
            )}
          </div>
        </section>
      )}

      {c.us && c.us.years.length > 0 && (
        <section aria-labelledby="us-heading" className="mb-8 rounded-lg border border-border bg-surface p-4 sm:p-5">
          <h2 id="us-heading" className="text-lg font-semibold text-fg">US H-1B new-hire approvals by fiscal year</h2>
          <p className="mt-1 text-sm text-muted">
            USCIS decisions on new-employment petitions, summed over the names {c.name} files under. US fiscal years run
            October to September. Approvals are not job openings.
          </p>
          <USChart years={c.us.years} />
          <details className="mt-5">
            <summary className="cursor-pointer text-sm font-medium text-accent underline-offset-4 hover:underline">
              Show the numbers
            </summary>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[28rem] border-collapse text-left text-sm">
                <thead className="border-b border-border text-xs uppercase tracking-wide text-muted">
                  <tr>
                    <th scope="col" className="py-2 pr-4 font-medium">Fiscal year</th>
                    <th scope="col" className="py-2 pr-4 text-right font-medium">New-hire approvals</th>
                    <th scope="col" className="py-2 pr-4 text-right font-medium">All approvals</th>
                    <th scope="col" className="py-2 text-right font-medium">Denials</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border tabular-nums">
                  {c.us.years.map((y) => (
                    <tr key={y.year}>
                      <th scope="row" className="py-1.5 pr-4 font-normal text-fg">FY{y.year}</th>
                      <td className="py-1.5 pr-4 text-right text-fg">{formatNumber(y.approvals_new)}</td>
                      <td className="py-1.5 pr-4 text-right text-muted">{formatNumber(y.approvals_total)}</td>
                      <td className="py-1.5 text-right text-muted">{formatNumber(y.denials_total)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </section>
      )}

      {c.records_total > 0 && <Records records={c.records} total={c.records_total} />}
    </article>
  );
}

function StatusPill({ on }: { on: boolean }) {
  return on ? (
    <span className="inline-flex shrink-0 items-center gap-1 rounded-full border border-positive/30 px-2 py-0.5 text-xs font-medium text-positive">
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M20 6 9 17l-5-5" />
      </svg>
      Can sponsor
    </span>
  ) : (
    <span className="inline-flex shrink-0 items-center gap-1 rounded-full border border-border px-2 py-0.5 text-xs font-medium text-muted">
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" aria-hidden="true">
        <path d="M5 12h14" />
      </svg>
      Not current
    </span>
  );
}

function CardHeader({ presence }: { presence: CountryPresence }) {
  return (
    <header className="flex items-start justify-between gap-3">
      <div>
        <h3 className="font-semibold text-fg">{countryName(presence.country)}</h3>
        <p className="text-xs text-muted">
          {SOURCE_NAMES[presence.source] ?? (presence.source_url ? sourceLabel(presence.source_url) : presence.source)}
        </p>
      </div>
      <StatusPill on={presence.can_sponsor} />
    </header>
  );
}

function CardFooter({ presence, linkText }: { presence: CountryPresence; linkText: string }) {
  return (
    <p className="mt-4 text-xs text-muted">
      Last checked {formatDate(presence.last_updated)}
      {presence.source_url && (
        <>
          {" · "}
          <ExternalLink href={presence.source_url}>{linkText}</ExternalLink>
        </>
      )}
    </p>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-3">
      <dt className="text-muted">{label}</dt>
      <dd className="text-fg">{children}</dd>
    </div>
  );
}

function RegisterCard({ presence: p }: { presence: CountryPresence }) {
  const idLabel = REGISTRATION_LABEL[p.country];
  return (
    <article className="rounded-lg border border-border bg-surface p-4">
      <CardHeader presence={p} />
      <dl className="mt-3 space-y-2 text-sm">
        {p.routes.length > 0 && (
          <Fact label={p.can_sponsor ? "Routes" : "Routes it had"}>
            <ul className="flex flex-wrap gap-1.5">
              {p.routes.map((r) => (
                <li key={r} className="rounded border border-border bg-subtle px-1.5 py-0.5 text-xs">{r}</li>
              ))}
            </ul>
          </Fact>
        )}
        {p.ratings.length > 0 && <Fact label="Rating">{p.ratings.join(", ")}</Fact>}
        {p.locations.length > 0 && <Fact label="Locations">{p.locations.join(", ")}</Fact>}
        {idLabel && p.registration_ids.length > 0 && (
          <Fact label={`${idLabel} number`}>
            <span className="tabular-nums">{p.registration_ids.join(", ")}</span>
          </Fact>
        )}
        {p.records !== null && (
          <Fact label="Register entries">
            <span className="tabular-nums">{formatNumber(p.records)}</span>
            {p.active_records !== p.records && (
              <span className="text-muted"> ({formatNumber(p.active_records ?? 0)} current)</span>
            )}
          </Fact>
        )}
      </dl>
      <CardFooter presence={p} linkText="Check the official register" />
    </article>
  );
}

function USCard({ presence: p, us }: { presence: CountryPresence; us: NonNullable<CompanyDetail["us"]> }) {
  const latest = us.latest;
  const shown = us.petitioners.slice(0, MAX_FILING_NAMES);
  const rest = us.petitioners.slice(MAX_FILING_NAMES);
  return (
    <article className="rounded-lg border border-border bg-surface p-4">
      <CardHeader presence={p} />
      {latest && (
        <div className="mt-3">
          <p className="text-2xl font-semibold tabular-nums text-fg">{formatNumber(latest.approvals_new)}</p>
          <p className="text-sm text-muted">new-hire H-1B approvals in FY{latest.year}</p>
          <p className="mt-1 text-sm tabular-nums text-muted">
            {formatNumber(latest.approvals_total)} approvals in all · {formatNumber(latest.denials_total)} denied
          </p>
        </div>
      )}
      {us.petitioners.length > 0 && (
        <div className="mt-3 text-sm">
          <p className="text-muted">Files with USCIS as</p>
          <ul className="mt-1 space-y-0.5 text-xs text-fg">
            {shown.map((n) => (
              <li key={n.name} className="break-words">
                {n.name}
                {n.state && <span className="text-muted"> · {n.state}</span>}
              </li>
            ))}
          </ul>
          {rest.length > 0 && (
            <details className="mt-1">
              <summary className="cursor-pointer text-xs text-accent">and {rest.length} more</summary>
              <ul className="mt-1 space-y-0.5 text-xs text-fg">
                {rest.map((n) => (
                  <li key={n.name} className="break-words">{n.name}</li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
      <CardFooter presence={p} linkText="USCIS H-1B Employer Data Hub" />
    </article>
  );
}

function recordPlace(r: RegisterRecord): string {
  return [r.city, r.region].filter(Boolean).join(", ") || (r.registration_id ? `${REGISTRATION_LABEL[r.country] ?? "No."} ${r.registration_id}` : "—");
}

function Records({ records, total }: { records: RegisterRecord[]; total: number }) {
  return (
    <section aria-labelledby="records-heading">
      <h2 id="records-heading" className="text-lg font-semibold text-fg">
        Register entries <span className="font-normal tabular-nums text-muted">({formatNumber(total)})</span>
      </h2>
      <p className="mb-3 mt-1 text-sm text-muted">
        The register listings merged into this company{total > records.length ? `; the first ${formatNumber(records.length)} are shown` : ""}.
      </p>
      <div className="overflow-hidden rounded-lg border border-border bg-surface">
        <table className="w-full table-fixed border-collapse text-left text-sm">
          <thead className="border-b border-border bg-subtle text-xs uppercase tracking-wide text-muted">
            <tr>
              <th scope="col" className="px-4 py-2.5 font-medium">Name on the register</th>
              <th scope="col" className="hidden w-[20%] px-4 py-2.5 font-medium sm:table-cell">Location</th>
              <th scope="col" className="hidden w-[30%] px-4 py-2.5 font-medium md:table-cell">Routes</th>
              <th scope="col" className="w-[28%] px-4 py-2.5 font-medium sm:w-[18%]">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {records.map((r) => (
              <tr key={r.id} className="align-top">
                <td className="px-4 py-3">
                  <div className="break-words font-medium text-fg">{r.name}</div>
                  <div className="mt-0.5 text-xs text-muted">
                    {countryName(r.country)}
                    <span className="sm:hidden"> · {recordPlace(r)}</span>
                  </div>
                </td>
                <td className="hidden px-4 py-3 text-muted sm:table-cell">{recordPlace(r)}</td>
                <td className="hidden px-4 py-3 md:table-cell">
                  <ul className="flex flex-wrap gap-1.5">
                    {r.licences.map((l) => (
                      <li key={l.visa_route} title={l.rating ? `Rating ${l.rating}` : undefined} className="rounded border border-border bg-subtle px-1.5 py-0.5 text-xs text-fg">
                        {l.visa_route}
                      </li>
                    ))}
                  </ul>
                </td>
                <td className="px-4 py-3 text-xs">
                  {r.status === "active" ? (
                    <span className="text-fg">On the register</span>
                  ) : (
                    <span className="text-muted">Removed {r.removed_at ? formatDate(r.removed_at) : ""}</span>
                  )}
                  <div className="mt-1">
                    <ExternalLink href={r.source_url}>{sourceLabel(r.source_url)}</ExternalLink>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function ExternalLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="font-medium text-accent underline-offset-4 hover:underline">
      {children}
      <span aria-hidden="true"> ↗</span>
      <span className="sr-only"> (opens in a new tab)</span>
    </a>
  );
}

function CompanySkeleton() {
  return (
    <div aria-hidden="true">
      <div className="h-8 w-72 animate-pulse rounded bg-subtle" />
      <div className="mt-3 h-4 w-96 max-w-full animate-pulse rounded bg-subtle" />
      <div className="mt-6 grid gap-4 md:grid-cols-2">
        {[0, 1].map((i) => (
          <div key={i} className="h-44 animate-pulse rounded-lg border border-border bg-surface" />
        ))}
      </div>
      <div className="mt-8 h-72 animate-pulse rounded-lg border border-border bg-surface" />
    </div>
  );
}
