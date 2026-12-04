import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";

import { ListMemory } from "@/components/BackLink";
import { JobList } from "@/components/JobList";
import { ErrorPanel } from "@/components/Results";
import { api, ApiError, type CareersSite, type JobFilters, type JobSponsorship, type JobsPage } from "@/lib/api";
import { countryInText, countryName, countryShort, formatNumber, SEGMENTS, segmentShort } from "@/lib/format";
import { JOB_COUNTRIES, jobsHref, parseJobFilters } from "@/lib/jobs";
import { companyHref } from "@/lib/slug";

export const metadata: Metadata = {
  title: "Jobs at visa sponsors",
  description:
    "Open roles at tech companies licensed to sponsor work visas in the UK, the Netherlands, Denmark and the US, straight from their own job boards.",
  alternates: { canonical: "/jobs" },
};

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

const SPONSORSHIP: { key: JobSponsorship; label: string; hint: string }[] = [
  { key: "likely", label: "Can sponsor", hint: "Licensed to sponsor in the role’s country, and the posting doesn’t say no" },
  { key: "offered", label: "Says it sponsors", hint: "The posting itself says visa sponsorship is available" },
  { key: "any", label: "All roles", hint: "Every open role, including ones that say they can’t sponsor" },
];

export default function JobsPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <div className="mx-auto max-w-6xl px-4 sm:px-6">
      <section className="pb-8 pt-14 sm:pt-20">
        <p className="text-xs font-medium uppercase tracking-[0.16em] text-accent">Open roles</p>
        <h1 className="mt-4 max-w-3xl font-serif text-[2.9rem] leading-[1.02] tracking-tight text-fg sm:text-7xl">
          Jobs at companies that can sponsor.
        </h1>
        <p className="mt-5 max-w-2xl text-lg leading-relaxed text-muted">
          Roles from tech companies’ own job boards, checked daily, at employers licensed to sponsor work visas. A
          listing isn’t a promise of sponsorship: we show what each posting says, in its own words.
        </p>
      </section>
      <Suspense fallback={<BoardSkeleton />}>
        <Board searchParams={searchParams} />
      </Suspense>
      <ListMemory />
    </div>
  );
}

const chip = (on: boolean) =>
  `inline-flex h-10 items-center gap-1.5 rounded-full border px-4 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 ${
    on ? "border-fg bg-fg text-bg" : "border-border bg-surface text-fg hover:border-fg/40"
  }`;
const count = (on: boolean) => `tabular-nums ${on ? "text-bg/70" : "text-muted"}`;

async function Board({ searchParams }: { searchParams: SearchParams }) {
  await connection(); // request-time on purpose: rows show "posted 3 days ago" from the current time
  const f = parseJobFilters(await searchParams);
  let data: JobsPage;
  try {
    data = await api.jobs(f);
  } catch (e) {
    return <ErrorPanel title="Couldn’t load jobs" message={e instanceof ApiError ? e.message : "Something went wrong."} />;
  }
  const go = (change: Partial<JobFilters>) => jobsHref({ ...f, page: 1, ...change });
  const companyName = f.company ? (data.items[0]?.company.name ?? null) : null;

  return (
    <>
      <div className="space-y-4">
        <form action="/jobs" method="get" role="search" className="flex max-w-2xl gap-2">
          <label htmlFor="jobs-q" className="sr-only">Search roles</label>
          <input
            id="jobs-q"
            name="q"
            defaultValue={f.q}
            placeholder="Role, team or company, e.g. backend, design, Stripe"
            className="h-12 min-w-0 flex-1 rounded-full border border-border bg-surface px-5 text-base text-fg placeholder:text-muted focus:border-fg/40 focus:outline-none"
          />
          {f.country && <input type="hidden" name="country" value={f.country} />}
          {f.tech && <input type="hidden" name="tech" value={f.tech === "tech" ? "1" : f.tech} />}
          {f.sponsorship !== "likely" && <input type="hidden" name="sponsor" value={f.sponsorship} />}
          {f.remote && <input type="hidden" name="remote" value="1" />}
          {f.relocation && <input type="hidden" name="relocation" value="1" />}
          {f.company && <input type="hidden" name="company" value={f.company} />}
          <button type="submit" className="h-12 shrink-0 rounded-full bg-fg px-5 text-sm font-medium text-bg hover:opacity-90">
            Search
          </button>
        </form>

        <nav aria-label="Sponsorship" className="flex flex-wrap gap-2">
          {SPONSORSHIP.map((s) => (
            <Link key={s.key} href={go({ sponsorship: s.key })} title={s.hint} aria-current={f.sponsorship === s.key ? "page" : undefined} className={chip(f.sponsorship === s.key)} scroll={false}>
              {s.label}
            </Link>
          ))}
        </nav>

        <nav aria-label="Country" className="flex flex-wrap gap-2">
          <Link href={go({ country: "" })} aria-current={!f.country ? "page" : undefined} className={chip(!f.country)} scroll={false}>
            All countries
          </Link>
          {JOB_COUNTRIES.map((c) => (
            <Link key={c} href={go({ country: c })} aria-current={f.country === c ? "page" : undefined} className={chip(f.country === c)} scroll={false}>
              {countryName(c)} <span className={count(f.country === c)}>{formatNumber(data.countries[c] ?? 0)}</span>
            </Link>
          ))}
        </nav>

        <nav aria-label="Kind of company and role" className="flex flex-wrap gap-2">
          <Link href={go({ tech: "" })} className={chip(!f.tech)} scroll={false}>
            All tech
          </Link>
          {SEGMENTS.map((s) => (
            <Link key={s.key} href={go({ tech: f.tech === s.key ? "" : s.key })} aria-pressed={f.tech === s.key} className={chip(f.tech === s.key)} scroll={false}>
              {s.short}
            </Link>
          ))}
          <Link href={go({ remote: !f.remote })} aria-pressed={f.remote} className={chip(f.remote)} scroll={false}>
            Remote
          </Link>
          <Link href={go({ relocation: !f.relocation })} aria-pressed={f.relocation} className={chip(f.relocation)} scroll={false}>
            Relocation support
          </Link>
        </nav>
      </div>

      <section aria-labelledby="jobs-heading" className="mt-10">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h2 id="jobs-heading" className="text-sm text-muted">
            <span className="tabular-nums text-fg">{formatNumber(data.total)}</span>{" "}
            {data.total === 1 ? "role" : "roles"}
            {f.country && ` in ${countryInText(f.country)}`}
            {companyName && f.company && (
              <>
                {" "}at{" "}
                <Link href={companyHref(f.company, companyName)} className="text-fg underline-offset-4 hover:underline">
                  {companyName}
                </Link>
              </>
            )}
            , newest first
          </h2>
          {f.company && (
            <Link href={go({ company: null })} className="text-sm font-medium text-accent underline-offset-4 hover:underline" scroll={false}>
              All companies
            </Link>
          )}
        </div>

        {data.items.length ? (
          <JobList jobs={data.items} />
        ) : (
          <div className="rounded-2xl border border-dashed border-border px-6 py-14 text-center">
            <p className="font-serif text-2xl text-fg">No roles match.</p>
            <p className="mx-auto mt-2 max-w-sm text-sm text-muted">
              Try another country or a broader search
              {f.sponsorship !== "any" ? ", or include every role." : "."}
            </p>
            {f.sponsorship !== "any" && (
              <Link href={go({ sponsorship: "any" })} className="mt-5 inline-flex h-10 items-center rounded-full bg-fg px-5 text-sm font-medium text-bg hover:opacity-90">
                Show all roles
              </Link>
            )}
          </div>
        )}

        {data.pages > 1 && (
          <nav aria-label="Pages" className="mt-6 flex items-center justify-between gap-4 text-sm">
            {data.page > 1 ? (
              <Link href={jobsHref({ ...f, page: data.page - 1 })} className={chip(false)}>← Newer</Link>
            ) : <span />}
            <span className="tabular-nums text-muted">
              Page {formatNumber(data.page)} of {formatNumber(data.pages)}
            </span>
            {data.page < data.pages ? (
              <Link href={jobsHref({ ...f, page: data.page + 1 })} className={chip(false)}>Older →</Link>
            ) : <span />}
          </nav>
        )}

        <p className="mt-8 max-w-2xl text-xs leading-relaxed text-muted">
          Roles come from the public job boards companies publish on Greenhouse, Ashby and Lever, and link to the
          posting on the company’s own page: apply there.
        </p>
      </section>

      {data.page === 1 && !f.company && !f.q && (
        <Suspense fallback={null}>
          <Elsewhere country={f.country} tech={f.tech} />
        </Suspense>
      )}
    </>
  );
}

const ELSEWHERE_SHOWN = 12;

/** Big sponsors whose roles live only on their own careers sites, so the list above can't include them. */
async function Elsewhere({ country, tech }: { country: string; tech: JobFilters["tech"] }) {
  const sites = await api.jobsElsewhere(country, tech).catch(() => []);
  if (!sites.length) return null;
  const shown = sites.slice(0, ELSEWHERE_SHOWN);
  const rest = sites.slice(ELSEWHERE_SHOWN);
  return (
    <section aria-labelledby="elsewhere-heading" className="mt-16">
      <h2 id="elsewhere-heading" className="font-serif text-3xl tracking-tight text-fg sm:text-4xl">
        Hiring on their own careers sites
      </h2>
      <p className="mt-2 max-w-2xl text-sm text-muted">
        These companies can sponsor{country ? ` in ${countryInText(country)}` : ""}, but list roles only on their own
        sites, which we don’t read. Biggest US sponsors first.
      </p>
      <ul className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {shown.map((c) => (
          <CareersCard key={c.id} site={c} />
        ))}
      </ul>
      {rest.length > 0 && (
        <details className="group mt-3">
          <summary className="cursor-pointer list-none text-sm font-medium text-accent [&::-webkit-details-marker]:hidden">
            {rest.length} more
          </summary>
          <ul className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {rest.map((c) => (
              <CareersCard key={c.id} site={c} />
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

function CareersCard({ site: c }: { site: CareersSite }) {
  return (
    <li className="flex items-center justify-between gap-3 rounded-2xl border border-border bg-surface px-4 py-3">
      <div className="min-w-0">
        <Link href={companyHref(c.id, c.name)} className="block truncate font-medium text-fg underline-offset-4 hover:underline">
          {c.name}
        </Link>
        <p className="mt-0.5 text-xs text-muted">
          {[segmentShort(c.segment), c.countries.map(countryShort).join(" · "),
            c.us_hires ? `${formatNumber(c.us_hires)} US hires` : null].filter(Boolean).join(" · ")}
        </p>
      </div>
      <a
        href={c.careers_url}
        target="_blank"
        rel="noopener"
        className="shrink-0 text-sm font-medium text-accent underline-offset-4 hover:underline"
      >
        Careers ↗<span className="sr-only"> at {c.name} (opens in a new tab)</span>
      </a>
    </li>
  );
}

function BoardSkeleton() {
  return (
    <div aria-hidden="true">
      <div className="h-12 max-w-2xl animate-pulse rounded-full bg-subtle" />
      <div className="mt-4 h-10 w-96 max-w-full animate-pulse rounded-full bg-subtle" />
      <div className="mt-10 space-y-px overflow-hidden rounded-2xl border border-border">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="h-28 animate-pulse bg-surface" />
        ))}
      </div>
    </div>
  );
}
