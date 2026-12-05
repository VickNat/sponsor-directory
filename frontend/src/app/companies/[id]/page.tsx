import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { BackLink } from "@/components/BackLink";
import { SignalPill } from "@/components/JobBoard";
import { Monogram } from "@/components/Monogram";
import { ErrorPanel } from "@/components/Results";
import { RouteChip, RouteGlossary } from "@/components/RouteInfo";
import { USChart } from "@/components/USChart";
import { PartnerCard } from "@/components/PartnerCard";
import { WatchCompanyButton } from "@/components/SaveControls";
import { api, ApiError, type CompanyDetail, type CountryPresence, type Marks, type RegisterRecord } from "@/lib/api";
import { authConfigured } from "@/lib/auth-config";
import {
  byCountryOrder,
  countryInText,
  countryName,
  countryShort,
  formatDate,
  formatNumber,
  REGISTRATION_LABEL,
  SOURCE_NAMES,
  segmentShort,
  sourceLabel,
} from "@/lib/format";
import { JOB_COUNTRIES, jobsHref, parseJobFilters, postedAgo } from "@/lib/jobs";
import { companyHref, parseCompanySlug } from "@/lib/slug";
import { partnersOn, pickPartner } from "@/lib/partners";
import { getViewer, userApi } from "@/lib/viewer";

type Props = { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | string[] | undefined>> };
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
export default function CompanyPage({ params, searchParams }: Props) {
  return (
    <div className="mx-auto max-w-[1200px] px-4 pt-7 sm:px-6">
      <BackLink />
      <div className="mt-7">
        <Suspense fallback={<CompanySkeleton />}>
          {Promise.all([params, searchParams]).then(([{ id }, sp]) => (
            <Company id={id} rolesCountry={typeof sp.roles === "string" ? sp.roles.toUpperCase() : ""} />
          ))}
        </Suspense>
      </div>
      <RouteGlossary />
    </div>
  );
}

const action =
  "inline-flex h-[46px] items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface px-4 font-semibold text-fg hover:border-fg/40";

async function Company({ id, rolesCountry }: { id: string; rolesCountry: string }) {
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
  const sponsorsIn = [...new Set(current.map((p) => p.country))].sort(byCountryOrder);
  const rows = [...c.countries].sort(
    (a, b) => Number(b.can_sponsor) - Number(a.can_sponsor) || byCountryOrder(a.country, b.country),
  );
  const segment = segmentShort(c.segment);
  const meta = [
    c.sector,
    c.hq_country && `Headquartered in ${countryInText(c.hq_country)}${c.hq_region && c.hq_country === "US" ? ` (${c.hq_region})` : ""}`,
    c.ticker && `Ticker ${c.ticker}`,
  ].filter(Boolean);
  const rolesHref = jobsHref({ company: c.id, sponsorship: "any", country: "" });
  const viewer = authConfigured ? await getViewer() : null;
  const showPartners = await partnersOn();
  const watching = viewer
    ? await userApi<Marks>(viewer, "GET", `/me/marks?companies=${c.id}`).then((m) => m.watched.includes(c.id), () => false)
    : false;

  return (
    <article>
      <JsonLd c={c} />
      <header className="flex flex-wrap items-end justify-between gap-7">
        <div className="flex min-w-0 items-center gap-5">
          <Monogram name={c.name} size="lg" />
          <div className="min-w-0">
            <h1 className="break-words font-serif text-[2.75rem] font-normal leading-none tracking-[-0.025em] sm:text-[4rem]">{c.name}</h1>
            <p className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted">
              {segment && <span className="rounded-full bg-accent-soft px-2.5 py-px font-semibold text-accent">{segment}</span>}
              {c.lists.includes("sp500") && <span className="rounded-full bg-subtle px-2.5 py-px font-semibold text-fg-soft">S&amp;P 500</span>}
              {meta.map((m, i) => (
                <span key={i}>
                  {i > 0 && <span aria-hidden="true" className="mr-2">·</span>}
                  {m}
                </span>
              ))}
            </p>
            {c.aliases.length > 0 && <p className="mt-1 text-[13px] text-muted">Also known as {c.aliases.join(", ")}</p>}
          </div>
        </div>
        <div className="flex flex-wrap gap-2.5">
          {authConfigured && <WatchCompanyButton companyId={c.id} watching={watching} signedIn={Boolean(viewer)} />}
          {c.open_roles > 0 && (
            <Link href={rolesHref} className="inline-flex h-[46px] items-center rounded-[10px] bg-accent px-5 font-semibold text-accent-fg hover:opacity-90">
              See {formatNumber(c.open_roles)} open {c.open_roles === 1 ? "role" : "roles"}
            </Link>
          )}
          {c.careers_url && (
            <a href={c.careers_url} target="_blank" rel="noopener noreferrer" className={action}>
              Careers site <ArrowOut />
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          )}
          {c.website && (
            <a href={c.website} target="_blank" rel="noopener noreferrer" className={action}>
              Website <ArrowOut />
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          )}
        </div>
      </header>

      <KeyFacts c={c} sponsorsIn={sponsorsIn} />

      {c.status === "inactive" && (
        <p className="mt-6 rounded-xl border border-dashed border-border-strong px-5 py-4 text-sm leading-relaxed text-muted">
          {c.countries.length
            ? "No current sponsorship: its register entries have been removed and it has no US H-1B approvals in the years we track."
            : "We have no sponsorship data for this company: it isn’t on the UK, Dutch or Danish sponsor registers and has no US H-1B approvals in the years we track (FY2019 onwards)."}
        </p>
      )}

      {rows.length > 0 && (
        <Section id="where" title={`Where ${c.name} can sponsor`}>
          <div className="overflow-x-auto rounded-[14px] border border-border bg-surface">
            <table className="w-full min-w-[760px] border-collapse text-left text-sm">
              <thead>
                <tr className="eyebrow text-muted">
                  {["Country", "Status", "Routes", "Details", "Source"].map((h) => (
                    <th key={h} scope="col" className="border-b border-border px-5 py-3.5 font-normal">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((p) => (
                  <WhereRow key={p.source + p.country} presence={p} us={p.source === "us_uscis" ? c.us : null} />
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      {showPartners && sponsorsIn.length > 0 && (
        <div className="mt-6">
          <PartnerCard partner={pickPartner(sponsorsIn, c.id)} placement="company" country={sponsorsIn[0]} variant="row" />
        </div>
      )}

      {((c.us && c.us.years.length > 0) || c.open_roles > 0) && (
        <div className="mt-14 flex flex-wrap items-start gap-6 sm:mt-16">
          {c.us && c.us.years.length > 0 && <USHires name={c.name} us={c.us} />}
          {c.open_roles > 0 && (
            <Suspense fallback={<div className="h-80 min-w-0 flex-[999_1_520px] animate-pulse rounded-[14px] bg-subtle" aria-hidden="true" />}>
              <OpenRoles c={c} country={rolesCountry} rolesHref={rolesHref} />
            </Suspense>
          )}
        </div>
      )}

      {c.records_total > 0 && <Records records={c.records} total={c.records_total} />}
    </article>
  );
}

function ArrowOut() {
  return (
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" aria-hidden="true">
      <path d="M7 17 17 7M8 7h9v9" />
    </svg>
  );
}

function Section({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section aria-labelledby={`${id}-heading`} className="mt-14 sm:mt-16">
      <h2 id={`${id}-heading`} className="mb-5 font-serif text-[1.9rem] font-normal tracking-[-0.015em] sm:text-[2.15rem]">
        {title}
      </h2>
      {children}
    </section>
  );
}

/** Four facts at a glance: where, US hires (and the change), routes, open roles. */
function KeyFacts({ c, sponsorsIn }: { c: CompanyDetail; sponsorsIn: string[] }) {
  const latest = c.us?.latest ?? null;
  const prev = latest ? c.us?.years.find((y) => y.year === latest.year - 1) : undefined;
  const delta = latest && prev ? latest.approvals_new - prev.approvals_new : null;
  const routes = new Set(c.countries.filter((p) => p.can_sponsor).flatMap((p) => (p.source === "us_uscis" ? ["H-1B"] : p.routes)));
  const facts = [
    { label: "Can sponsor in", value: sponsorsIn.length ? sponsorsIn.map(countryShort).join(" · ") : "Nowhere now", note: sponsorsIn.length ? sponsorsIn.map(countryName).join(", ") : "No current licence" },
    { label: latest ? `US hires FY${String(latest.year).slice(2)}` : "US hires", value: latest ? formatNumber(latest.approvals_new) : "–",
      note: delta === null || !prev ? (latest ? "New H-1B employment" : "No H-1B approvals") : delta === 0 ? `Same as FY${String(prev.year).slice(2)}` : `${delta > 0 ? "Up" : "Down"} ${formatNumber(Math.abs(delta))} on FY${String(prev.year).slice(2)}` },
    { label: "Visa routes now", value: formatNumber(routes.size), note: [...routes].slice(0, 2).join(", ") + (routes.size > 2 ? "…" : "") || "None current" },
    { label: "Open roles", value: formatNumber(c.open_roles), note: c.open_roles ? "On its own job board" : c.careers_url ? "See its careers site" : "No job feed we read" },
  ];
  return (
    <dl className="mt-9 grid grid-cols-2 gap-px overflow-hidden rounded-[14px] border border-border bg-border lg:grid-cols-4">
      {facts.map((f) => (
        <div key={f.label} className="bg-surface px-5 py-5">
          <dt className="eyebrow text-muted">{f.label}</dt>
          <dd className="mt-2.5 font-mono text-[1.6rem] font-medium leading-tight tracking-[-0.02em] text-fg sm:text-[1.75rem]">{f.value}</dd>
          <dd className="mt-0.5 truncate text-[13px] text-muted">{f.note}</dd>
        </div>
      ))}
    </dl>
  );
}

function StatusPill({ on }: { on: boolean }) {
  return on ? (
    <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-accent-soft px-2.5 py-0.5 text-xs font-semibold text-accent">
      <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />
      Can sponsor
    </span>
  ) : (
    <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-subtle px-2.5 py-0.5 text-xs font-semibold text-muted">
      <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />
      Not current
    </span>
  );
}

/** One row of "Where it can sponsor": a register entry or the US H-1B record. */
function WhereRow({ presence: p, us }: { presence: CountryPresence; us: US | null }) {
  const cell = "border-b border-border px-5 py-4 align-top";
  const idLabel = REGISTRATION_LABEL[p.country];
  let routes: React.ReactNode;
  let details: string[];
  if (p.source === "us_uscis" && us) {
    routes = <RouteChip route="H-1B" />;
    const latest = us.latest;
    details = [
      latest ? `${formatNumber(latest.approvals_new)} new hires approved in FY${latest.year}` : "No recent approvals",
      us.petitioners.length ? `Files as ${us.petitioners.slice(0, MAX_FILING_NAMES).map((n) => n.name).join(", ")}${us.petitioners.length > MAX_FILING_NAMES ? ` +${us.petitioners.length - MAX_FILING_NAMES}` : ""}` : "",
    ];
  } else {
    routes = p.routes.length ? (
      <span className="flex flex-wrap gap-1.5">
        {p.routes.map((r) => (
          <RouteChip key={r} route={r} />
        ))}
      </span>
    ) : (
      <span className="text-muted">–</span>
    );
    details = [
      p.ratings.length ? `Rating ${p.ratings.join(", ")}` : "",
      p.locations.length ? p.locations.slice(0, 3).join(", ") + (p.locations.length > 3 ? ` +${p.locations.length - 3}` : "") : "",
      idLabel && p.registration_ids.length ? `${idLabel} ${p.registration_ids.join(", ")}` : "",
      p.records !== null && p.records > 1 ? `${formatNumber(p.records)} entries` : "",
    ];
  }
  return (
    <tr>
      <th scope="row" className={`${cell} whitespace-nowrap font-semibold`}>
        <span className="mr-2.5 rounded-[5px] border border-fg/70 px-1.5 py-px font-mono text-xs font-medium">{p.country}</span>
        {countryName(p.country)}
      </th>
      <td className={`${cell} whitespace-nowrap`}><StatusPill on={p.can_sponsor} /></td>
      <td className={cell}>{routes}</td>
      <td className={`${cell} text-fg-soft`}>{details.filter(Boolean).join(" · ") || "–"}</td>
      <td className={`${cell} whitespace-nowrap`}>
        {p.source_url ? (
          <ExternalLink href={p.source_url}>{SOURCE_NAMES[p.source] ? SHORT_SOURCE[p.source] ?? sourceLabel(p.source_url) : sourceLabel(p.source_url)}</ExternalLink>
        ) : (
          <span>{SHORT_SOURCE[p.source] ?? p.source}</span>
        )}
        <span className="block text-xs text-muted">{p.last_updated ? `Checked ${formatDate(p.last_updated)}` : ""}</span>
      </td>
    </tr>
  );
}

const SHORT_SOURCE: Record<string, string> = {
  uk_register: "Home Office register",
  nl_ind: "IND public register",
  dk_siri: "SIRI Fast-track list",
  us_uscis: "USCIS data hub",
};

function USHires({ name, us }: { name: string; us: US }) {
  return (
    <section aria-labelledby="us-heading" className="min-w-0 flex-[1_1_380px] rounded-[14px] border border-border bg-surface p-6">
      <h2 id="us-heading" className="font-serif text-[1.6rem] font-normal tracking-[-0.01em]">US H-1B new hires</h2>
      <p className="mt-1 text-[13px] text-muted">Approved new-employment petitions for {name}, fiscal years Oct–Sep</p>
      <USChart years={us.years} />
      <details className="group mt-5 border-t border-border pt-4">
        <summary className="flex cursor-pointer list-none items-center gap-2 text-sm font-semibold text-accent [&::-webkit-details-marker]:hidden">
          <Chevron /> Show the numbers
        </summary>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[22rem] border-collapse text-left text-sm">
            <thead className="eyebrow text-muted">
              <tr className="border-b border-border">
                <th scope="col" className="py-2 pr-4 font-normal">Year</th>
                <th scope="col" className="py-2 pr-4 text-right font-normal">New hires</th>
                <th scope="col" className="py-2 pr-4 text-right font-normal">All approvals</th>
                <th scope="col" className="py-2 text-right font-normal">Denials</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border font-mono tabular-nums">
              {us.years.map((y) => (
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
    </section>
  );
}

const ROLES_SHOWN = 6;

/** The company's newest roles from its own job board, by country, with a link to the rest. */
async function OpenRoles({ c, country, rolesHref }: { c: CompanyDetail; country: string; rolesHref: string }) {
  const base = { ...parseJobFilters({}), company: c.id, sponsorship: "any" as const };
  const all = await api.jobs(base, ROLES_SHOWN).catch(() => null);
  if (!all?.items.length) return null;
  const counts = all.countries;
  const tab = JOB_COUNTRIES.includes(country) && counts[country] ? country : "";
  const data = tab ? await api.jobs({ ...base, country: tab }, ROLES_SHOWN).catch(() => all) : all;
  const tabs = [{ code: "", label: "All", n: c.open_roles }, ...JOB_COUNTRIES.filter((k) => counts[k]).map((k) => ({ code: k, label: countryShort(k), n: counts[k] }))];
  const page = companyHref(c.id, c.name);
  return (
    <section aria-labelledby="roles-heading" className="min-w-0 flex-[999_1_520px]">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="roles-heading" className="font-serif text-[1.6rem] font-normal tracking-[-0.01em]">Open roles</h2>
        {tabs.length > 2 && (
          <nav aria-label="Roles by country" className="flex gap-1 rounded-full bg-subtle p-1">
            {tabs.map((t) => (
              <Link
                key={t.code || "all"}
                href={t.code ? `${page}?roles=${t.code}#roles-heading` : `${page}#roles-heading`}
                scroll={false}
                aria-current={tab === t.code ? "true" : undefined}
                className={`inline-flex h-8 items-center gap-1.5 rounded-full px-3.5 text-[13px] font-medium ${tab === t.code ? "bg-surface text-fg shadow-sm" : "text-fg-soft hover:text-fg"}`}
              >
                {t.label} <span className="font-mono text-xs text-muted">{formatNumber(t.n)}</span>
              </Link>
            ))}
          </nav>
        )}
      </div>
      <ol className="mt-4 border-t border-border">
        {data.items.map((j) => (
          <li key={j.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-border py-4">
            <div className="min-w-0">
              <Link href={jobsHref({ ...base, country: tab, job: j.id })} className="text-base font-semibold hover:text-accent">
                {j.title}
              </Link>
              <p className="mt-0.5 text-[13px] text-muted">
                {[j.department, j.location || j.countries.map(countryShort).join(", "), postedAgo(j.posted_at)].filter(Boolean).join(" · ")}
              </p>
            </div>
            <SignalPill job={j} />
          </li>
        ))}
      </ol>
      <Link href={tab ? jobsHref({ ...base, country: tab }) : rolesHref} className="mt-4 inline-flex items-center gap-2 font-semibold text-accent hover:underline">
        All {formatNumber(tab ? counts[tab] : c.open_roles)} roles{tab ? ` in ${countryInText(tab)}` : ""} at {c.name}
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
      </Link>
    </section>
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
