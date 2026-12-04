import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { BackLink } from "@/components/BackLink";
import { JobList } from "@/components/JobList";
import { CountryBadges, ListBadges } from "@/components/Badges";
import { ErrorPanel } from "@/components/Results";
import { RouteChip, RouteGlossary } from "@/components/RouteInfo";
import { USChart } from "@/components/USChart";
import { api, ApiError, type CompanyDetail, type CountryPresence, type RegisterRecord } from "@/lib/api";
import {
  byCountryOrder,
  countryInText,
  countryName,
  formatDate,
  formatNumber,
  REGISTRATION_LABEL,
  SOURCE_NAMES,
  sourceLabel,
} from "@/lib/format";
import { jobsHref, parseJobFilters } from "@/lib/jobs";
import { companyHref, parseCompanySlug } from "@/lib/slug";

type Props = { params: Promise<{ id: string }> };
type US = NonNullable<CompanyDetail["us"]>;

const MAX_FILING_NAMES = 4;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const id = parseCompanySlug((await params).id);
  if (!id) return { title: "Company not found" };
  try {
    const c = await api.company(id);
    const url = companyHref(c.id, c.name);
    const description = describe(c);
    return {
      title: `${c.name} visa sponsorship`,
      description,
      alternates: { canonical: url },
      openGraph: { title: `${c.name}: visa sponsorship`, description, url, type: "website" },
    };
  } catch {
    return { title: "Company not found" };
  }
}

/** One-sentence summary for search results and link previews. */
function describe(c: CompanyDetail): string {
  const now = [...new Set(c.countries.filter((p) => p.can_sponsor).map((p) => p.country))].sort(byCountryOrder);
  const places = now.map(countryInText);
  const where = places.length > 1 ? `${places.slice(0, -1).join(", ")} and ${places.at(-1)}` : places[0];
  const us = c.us?.latest;
  return [
    where ? `${c.name} can sponsor work visas in ${where}.` : `${c.name}: work visa sponsorship history.`,
    us && us.approvals_new > 0 ? `${formatNumber(us.approvals_new)} new H-1B hires approved in FY${us.year}.` : "",
    "From official sponsor registers and USCIS data.",
  ].filter(Boolean).join(" ");
}

/** schema.org data for search engines: the organization, its site and where it is based. */
function JsonLd({ c }: { c: CompanyDetail }) {
  const data = {
    "@context": "https://schema.org",
    "@type": "Organization",
    name: c.name,
    ...(c.aliases.length ? { alternateName: c.aliases } : {}),
    ...(c.website ? { url: c.website } : {}),
    ...(c.ticker ? { tickerSymbol: c.ticker } : {}),
    ...(c.hq_country ? { address: { "@type": "PostalAddress", addressCountry: c.hq_country } } : {}),
    ...(c.careers_url ? { sameAs: [c.careers_url] } : {}),
  };
  // "<" escaped so a name can never close the script tag.
  const json = JSON.stringify(data).replace(/</g, "\\u003c");
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: json }} />;
}

// The back link is a static shell; the company streams in once its id is known.
export default function CompanyPage({ params }: Props) {
  return (
    <div className="mx-auto max-w-6xl px-4 pt-8 sm:px-6 sm:pt-10">
      <BackLink />
      <div className="mt-8">
        <Suspense fallback={<CompanySkeleton />}>
          {params.then(({ id }) => (
            <Company id={id} />
          ))}
        </Suspense>
      </div>
      <RouteGlossary />
    </div>
  );
}

async function Company({ id }: { id: string }) {
  // Marks the request-time rendering as intentional, so generateMetadata's (uncached) fetch can
  // stream with the page instead of blocking it. Inside <Suspense>: the shell stays static.
  await connection();
  const companyId = parseCompanySlug(id);
  if (!companyId) notFound();
  let c: CompanyDetail;
  try {
    c = await api.company(companyId);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) notFound();
    return <ErrorPanel title="Couldn’t load this company" message={e instanceof ApiError ? e.message : "Something went wrong."} />;
  }

  const current = c.countries.filter((p) => p.can_sponsor);
  const sponsorsIn = [...new Set(current.map((p) => p.country))];
  const routes = new Set(current.flatMap((p) => (p.source === "us_uscis" ? ["H-1B"] : p.routes)));
  const hq = c.hq_country
    ? `Headquartered in ${countryName(c.hq_country)}${c.hq_region && c.hq_country === "US" ? ` (${c.hq_region})` : ""}`
    : null;
  const facts = [hq, c.sector, c.ticker && `Ticker ${c.ticker}`].filter(Boolean);
  const cards = [...c.countries].sort(
    (a, b) => Number(b.can_sponsor) - Number(a.can_sponsor) || byCountryOrder(a.country, b.country),
  );

  return (
    <article>
      <JsonLd c={c} />
      <header>
        <ListBadges lists={c.lists} segment={c.segment} />
        <h1 className="mt-3 break-words font-serif text-5xl leading-[1.02] tracking-tight text-fg sm:text-7xl">{c.name}</h1>
        {facts.length > 0 && <p className="mt-4 text-muted">{facts.join(" · ")}</p>}
        {c.aliases.length > 0 && <p className="mt-1 text-sm text-muted">Also known as {c.aliases.join(", ")}</p>}
        {(c.careers_url || c.website) && (
          <p className="mt-6 flex flex-wrap gap-3">
            {c.careers_url && (
              <a href={c.careers_url} target="_blank" rel="noopener noreferrer" className="inline-flex h-11 items-center gap-2 rounded-full bg-fg px-5 text-sm font-medium text-bg hover:opacity-90">
                Careers page <span aria-hidden="true">↗</span>
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
            )}
            {c.website && (
              <a href={c.website} target="_blank" rel="noopener noreferrer" className="inline-flex h-11 items-center gap-2 rounded-full border border-border bg-surface px-5 text-sm font-medium text-fg hover:border-fg/40">
                Website <span aria-hidden="true">↗</span>
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
            )}
          </p>
        )}
      </header>

      <KeyFacts sponsorsIn={sponsorsIn} routes={routes.size} entries={c.records_total} us={c.us} />

      {c.open_roles > 0 && (
        <Suspense fallback={<div className="mt-14 h-64 animate-pulse rounded-2xl border border-border bg-surface" aria-hidden="true" />}>
          <OpenRoles id={c.id} name={c.name} total={c.open_roles} />
        </Suspense>
      )}

      {c.status === "inactive" && (
        <p className="mt-6 rounded-2xl border border-dashed border-border px-5 py-4 text-sm leading-relaxed text-muted">
          {c.countries.length
            ? "No current sponsorship: its register entries have been removed and it has no US H-1B approvals in the years we track."
            : "We have no sponsorship data for this company: it isn’t on the UK, Dutch or Danish sponsor registers and has no US H-1B approvals in the years we track (FY2019 onwards)."}
        </p>
      )}

      {cards.length > 0 && (
        <Section id="where" title="Where it can sponsor">
          <div className="grid gap-4 md:grid-cols-2">
            {cards.map((p) =>
              p.source === "us_uscis" && c.us ? (
                <USCard key={p.source + p.country} presence={p} us={c.us} />
              ) : (
                <RegisterCard key={p.source + p.country} presence={p} />
              ),
            )}
          </div>
        </Section>
      )}

      {c.us && c.us.years.length > 0 && (
        <Section id="us" title="US H-1B new hires by year">
          <div className="rounded-2xl border border-border bg-surface p-5 sm:p-7">
            <p className="max-w-2xl text-sm leading-relaxed text-muted">
              USCIS approvals of new-employment H-1B petitions, summed over the names {c.name} files under. US fiscal
              years run October to September. Approvals are not job openings.
            </p>
            <USChart years={c.us.years} />
            <details className="group mt-6 border-t border-border pt-4">
              <summary className="flex cursor-pointer list-none items-center gap-2 text-sm font-medium text-accent [&::-webkit-details-marker]:hidden">
                <Chevron /> Show the numbers
              </summary>
              <div className="mt-4 overflow-x-auto">
                <table className="w-full min-w-[26rem] border-collapse text-left text-sm">
                  <thead className="text-xs uppercase tracking-[0.1em] text-muted">
                    <tr className="border-b border-border">
                      <th scope="col" className="py-2 pr-4 font-medium">Fiscal year</th>
                      <th scope="col" className="py-2 pr-4 text-right font-medium">New hires</th>
                      <th scope="col" className="py-2 pr-4 text-right font-medium">All approvals</th>
                      <th scope="col" className="py-2 text-right font-medium">Denials</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border tabular-nums">
                    {c.us.years.map((y) => (
                      <tr key={y.year}>
                        <th scope="row" className="py-2 pr-4 font-normal text-fg">FY{y.year}</th>
                        <td className="py-2 pr-4 text-right font-medium text-fg">{formatNumber(y.approvals_new)}</td>
                        <td className="py-2 pr-4 text-right text-muted">{formatNumber(y.approvals_total)}</td>
                        <td className="py-2 text-right text-muted">{formatNumber(y.denials_total)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          </div>
        </Section>
      )}

      {c.records_total > 0 && <Records records={c.records} total={c.records_total} />}
    </article>
  );
}

const ROLES_SHOWN = 6;

/** A few of the company's open roles from its own job board, newest first, and a link to the rest. */
async function OpenRoles({ id, name, total }: { id: number; name: string; total: number }) {
  const filters = { ...parseJobFilters({}), company: id, sponsorship: "any" as const };
  const data = await api.jobs(filters, ROLES_SHOWN).catch(() => null);
  if (!data?.items.length) return null;
  return (
    <Section id="roles" title="Open roles">
      <p className="-mt-2 mb-5 max-w-2xl text-sm text-muted">
        From {name}’s own job board, checked daily. Each role says what its posting says about visa sponsorship.
      </p>
      <JobList jobs={data.items} showCompany={false} />
      {total > data.items.length && (
        <p className="mt-4">
          <Link href={jobsHref(filters)} className="text-sm font-medium text-accent underline-offset-4 hover:underline">
            See all {formatNumber(total)} roles →
          </Link>
        </p>
      )}
    </Section>
  );
}

function Section({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section aria-labelledby={`${id}-heading`} className="mt-14 sm:mt-16">
      <h2 id={`${id}-heading`} className="mb-5 font-serif text-3xl tracking-tight text-fg sm:text-4xl">
        {title}
      </h2>
      {children}
    </section>
  );
}

/** Four facts at a glance: where, how many US hires (and the change), routes, register entries. */
function KeyFacts({ sponsorsIn, routes, entries, us }: { sponsorsIn: string[]; routes: number; entries: number; us: US | null }) {
  const latest = us?.latest ?? null;
  const prev = latest ? us?.years.find((y) => y.year === latest.year - 1) : undefined;
  const delta = latest && prev ? latest.approvals_new - prev.approvals_new : null;
  return (
    <dl className="mt-10 grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-border bg-border lg:grid-cols-4">
      <Fact label="Sponsors in">
        {sponsorsIn.length ? <CountryBadges countries={sponsorsIn} size="md" /> : <span className="text-base text-muted">Not currently</span>}
      </Fact>
      <Fact label={latest ? `US hires FY${String(latest.year).slice(2)}` : "US hires"}>
        {latest ? (
          <>
            <span className="text-3xl font-semibold tabular-nums tracking-tight">{formatNumber(latest.approvals_new)}</span>
            {delta !== null && delta !== 0 && prev && (
              <span className="mt-1 block text-sm font-normal text-muted">
                <span aria-hidden="true">{delta > 0 ? "↑" : "↓"}</span>
                <span className="sr-only">{delta > 0 ? "up" : "down"}</span> {formatNumber(Math.abs(delta))} vs FY
                {String(prev.year).slice(2)}
              </span>
            )}
          </>
        ) : (
          <span className="text-base text-muted">No H-1B approvals</span>
        )}
      </Fact>
      <Fact label="Visa routes now">
        <span className="text-3xl font-semibold tabular-nums tracking-tight">{formatNumber(routes)}</span>
      </Fact>
      <Fact label="Register entries">
        <span className="text-3xl font-semibold tabular-nums tracking-tight">{formatNumber(entries)}</span>
      </Fact>
    </dl>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="bg-surface px-5 py-5">
      <dt className="text-xs font-medium uppercase tracking-[0.12em] text-muted">{label}</dt>
      <dd className="mt-3 text-fg">{children}</dd>
    </div>
  );
}

function StatusPill({ on }: { on: boolean }) {
  return on ? (
    <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-positive/10 px-2.5 py-1 text-xs font-medium text-positive">
      <span className="h-1.5 w-1.5 rounded-full bg-positive" aria-hidden="true" />
      Can sponsor
    </span>
  ) : (
    <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-subtle px-2.5 py-1 text-xs font-medium text-muted">
      <span className="h-1.5 w-1.5 rounded-full bg-muted" aria-hidden="true" />
      Not current
    </span>
  );
}

function Card({ presence: p, linkText, children }: { presence: CountryPresence; linkText: string; children: React.ReactNode }) {
  return (
    <article className="flex flex-col rounded-2xl border border-border bg-surface p-6">
      <header className="flex items-start justify-between gap-3">
        <div>
          <h3 className="font-serif text-2xl leading-tight text-fg">{countryName(p.country)}</h3>
          <p className="mt-0.5 text-xs text-muted">
            {SOURCE_NAMES[p.source] ?? (p.source_url ? sourceLabel(p.source_url) : p.source)}
          </p>
        </div>
        <StatusPill on={p.can_sponsor} />
      </header>
      <div className="mt-5 flex-1">{children}</div>
      <p className="mt-6 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-4 text-xs text-muted">
        <span>Last checked {formatDate(p.last_updated)}</span>
        {p.source_url && <ExternalLink href={p.source_url}>{linkText}</ExternalLink>}
      </p>
    </article>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-1.5 sm:grid-cols-[8rem_minmax(0,1fr)] sm:gap-4">
      <dt className="text-muted">{label}</dt>
      <dd className="min-w-0 text-fg">{children}</dd>
    </div>
  );
}

function RegisterCard({ presence: p }: { presence: CountryPresence }) {
  const idLabel = REGISTRATION_LABEL[p.country];
  return (
    <Card presence={p} linkText="Official register">
      <dl className="space-y-4 text-sm">
        {p.routes.length > 0 && (
          <Row label={p.can_sponsor ? "Visa routes" : "Routes it had"}>
            <div className="flex flex-wrap gap-1.5">
              {p.routes.map((r) => (
                <RouteChip key={r} route={r} size="md" />
              ))}
            </div>
          </Row>
        )}
        {p.ratings.length > 0 && <Row label="Rating">{p.ratings.join(", ")}</Row>}
        {p.locations.length > 0 && <Row label="Locations">{p.locations.join(", ")}</Row>}
        {idLabel && p.registration_ids.length > 0 && (
          <Row label={`${idLabel} number`}>
            <span className="tabular-nums">{p.registration_ids.join(", ")}</span>
          </Row>
        )}
        {p.records !== null && p.records > 1 && (
          <Row label="Entries">
            <span className="tabular-nums">{formatNumber(p.records)}</span>
            {p.active_records !== p.records && (
              <span className="text-muted"> ({formatNumber(p.active_records ?? 0)} current)</span>
            )}
          </Row>
        )}
      </dl>
    </Card>
  );
}

function USCard({ presence: p, us }: { presence: CountryPresence; us: US }) {
  const latest = us.latest;
  const shown = us.petitioners.slice(0, MAX_FILING_NAMES);
  const rest = us.petitioners.slice(MAX_FILING_NAMES);
  return (
    <Card presence={p} linkText="USCIS data hub">
      <div className="flex flex-wrap items-center gap-1.5">
        <RouteChip route="H-1B" size="md" />
      </div>
      {latest && (
        <div className="mt-5">
          <p className="text-4xl font-semibold tabular-nums tracking-tight text-fg">{formatNumber(latest.approvals_new)}</p>
          <p className="mt-1 text-sm text-muted">new H-1B hires approved in FY{latest.year}</p>
          <p className="mt-1 text-sm tabular-nums text-muted">
            {formatNumber(latest.approvals_total)} approvals in all · {formatNumber(latest.denials_total)} denied
          </p>
        </div>
      )}
      {us.petitioners.length > 0 && (
        <div className="mt-5 text-sm">
          <p className="text-muted">Files with USCIS as</p>
          <ul className="mt-1.5 space-y-1 text-xs text-fg">
            {shown.map((n) => (
              <li key={n.name} className="break-words">
                {n.name}
                {n.state && <span className="text-muted"> · {n.state}</span>}
              </li>
            ))}
          </ul>
          {rest.length > 0 && (
            <details className="group mt-1.5">
              <summary className="flex cursor-pointer list-none items-center gap-1.5 text-xs font-medium text-accent [&::-webkit-details-marker]:hidden">
                <Chevron /> {rest.length} more
              </summary>
              <ul className="mt-1.5 space-y-1 text-xs text-fg">
                {rest.map((n) => (
                  <li key={n.name} className="break-words">{n.name}</li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
    </Card>
  );
}

function recordPlace(r: RegisterRecord): string {
  return (
    [r.city, r.region].filter(Boolean).join(", ") ||
    (r.registration_id ? `${REGISTRATION_LABEL[r.country] ?? "No."} ${r.registration_id}` : "")
  );
}

function Records({ records, total }: { records: RegisterRecord[]; total: number }) {
  return (
    <section aria-labelledby="records-heading" className="mt-14 sm:mt-16">
      <details className="group" open={total <= 3}>
        <summary className="flex cursor-pointer list-none items-center justify-between gap-4 [&::-webkit-details-marker]:hidden">
          <h2 id="records-heading" className="font-serif text-3xl tracking-tight text-fg sm:text-4xl">
            On the registers <span className="font-sans text-lg tabular-nums text-muted">{formatNumber(total)}</span>
          </h2>
          <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-border text-muted transition-transform group-open:rotate-180">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <path d="m6 9 6 6 6-6" />
            </svg>
          </span>
        </summary>
        <p className="mt-2 text-sm text-muted">
          The register listings merged into this company
          {total > records.length ? `; the first ${formatNumber(records.length)} are shown` : ""}.
        </p>
        <ul className="mt-5 divide-y divide-border overflow-hidden rounded-2xl border border-border bg-surface">
          {records.map((r) => {
            const where = recordPlace(r);
            return (
              <li key={r.id} className="grid gap-3 px-5 py-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-start sm:gap-6 sm:px-6">
                <div className="min-w-0">
                  <p className="break-words font-medium text-fg">{r.name}</p>
                  <p className="mt-0.5 text-sm text-muted">
                    {countryName(r.country)}
                    {where && ` · ${where}`}
                  </p>
                  {r.licences.length > 0 && (
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {r.licences.map((l) => (
                        <RouteChip key={l.visa_route} route={l.visa_route} />
                      ))}
                    </div>
                  )}
                </div>
                <div className="flex items-center justify-between gap-4 text-xs sm:flex-col sm:items-end">
                  {r.status === "active" ? (
                    <span className="text-fg">On the register</span>
                  ) : (
                    <span className="text-muted">Removed {r.removed_at ? formatDate(r.removed_at) : ""}</span>
                  )}
                  <ExternalLink href={r.source_url}>{sourceLabel(r.source_url)}</ExternalLink>
                </div>
              </li>
            );
          })}
        </ul>
      </details>
    </section>
  );
}

function Chevron() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" className="transition-transform group-open:rotate-90" aria-hidden="true">
      <path d="m9 6 6 6-6 6" />
    </svg>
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
      <div className="h-14 w-72 max-w-full animate-pulse rounded-lg bg-subtle" />
      <div className="mt-4 h-4 w-96 max-w-full animate-pulse rounded bg-subtle" />
      <div className="mt-10 h-28 animate-pulse rounded-2xl border border-border bg-surface" />
      <div className="mt-14 grid gap-4 md:grid-cols-2">
        {[0, 1].map((i) => (
          <div key={i} className="h-56 animate-pulse rounded-2xl border border-border bg-surface" />
        ))}
      </div>
    </div>
  );
}
