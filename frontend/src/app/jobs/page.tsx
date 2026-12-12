import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import { Fragment, Suspense } from "react";

import { ListMemory } from "@/components/BackLink";
import { ForYouCard } from "@/components/ForYou";
import { JobsKeys } from "@/components/JobsKeys";
import { JobsMemory } from "@/components/JobsMemory";
import { JobPreview, JobRow } from "@/components/JobBoard";
import { Monogram } from "@/components/Monogram";
import { PartnerCard } from "@/components/PartnerCard";
import { AlertButton, HideJobButton, SaveJobButton } from "@/components/SaveControls";
import { ErrorPanel } from "@/components/Results";
import { type Alert, type AlertFilters, api, ApiError, type CareersSite, type Job, type JobFilters, type JobSponsorship, type JobsPage, type Marks } from "@/lib/api";
import { authConfigured } from "@/lib/auth-config";
import { countryInText, countryName, countryShort, formatDate, formatNumber, SEGMENTS, segmentShort } from "@/lib/format";
import { alertFilters, JOB_COUNTRIES, jobsHref, parseJobFilters } from "@/lib/jobs";
import { partnersOn, pickPartner } from "@/lib/partners";
import { forYouPref, lastVisitSince, preferredCountry } from "@/lib/prefs-server";
import { LEVELS, levelLabel, ROLE_TYPES, roleLabel } from "@/lib/roles";
import { companyHref } from "@/lib/slug";
import { getViewer, userApi } from "@/lib/viewer";

export const metadata: Metadata = {
  title: "Jobs at visa sponsors",
  description:
    "Open roles at employers licensed to sponsor work visas in the UK, the Netherlands, Denmark and the US, straight from their own job boards.",
  alternates: { canonical: "/jobs" },
};

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

const SPONSORSHIP: { key: JobSponsorship; label: string; hint: string }[] = [
  { key: "likely", label: "Can sponsor", hint: "Licensed there, and the posting doesn’t say no" },
  { key: "offered", label: "Says it sponsors", hint: "The posting promises sponsorship" },
  { key: "any", label: "All roles", hint: "Including roles that can’t sponsor" },
];
const PAGE = 25;
const RUN = 2; // roles in a row from one company before the rest fold into "+N more"

type ListRow = { kind: "job"; job: Job } | { kind: "more"; company: Job["company"]; n: number };

/** The page's roles, with long runs from one company folded so a big hirer can't fill the page.
 * Filtered to one company, everything shows; the selected role always shows. */
function listRows(items: Job[], f: JobFilters): ListRow[] {
  if (f.company) return items.map((job) => ({ kind: "job", job }));
  const rows: ListRow[] = [];
  for (let i = 0; i < items.length; ) {
    let k = i;
    while (k < items.length && items[k].company.id === items[i].company.id) k++;
    const run = items.slice(i, k);
    const keep = run.filter((j, n) => n < RUN || j.id === f.job);
    for (const job of keep) rows.push({ kind: "job", job });
    if (run.length > keep.length) rows.push({ kind: "more", company: run[0].company, n: run.length - keep.length });
    i = k;
  }
  return rows;
}
const LIST_PARTNER_AT = 6; // one partner row, after the sixth role
const EMPTY_MARKS: Marks = { saved: {}, hidden: [], watched: [] };

const sameSearch = (a: AlertFilters, b: AlertFilters) =>
  (a.q ?? "").toLowerCase() === (b.q ?? "").toLowerCase() && a.country === b.country && a.segment === b.segment &&
  a.sponsorship === b.sponsorship && a.remote === b.remote && a.relocation === b.relocation &&
  (a.role_type ?? null) === (b.role_type ?? null) && (a.level ?? null) === (b.level ?? null);

export default function JobsPageRoute({ searchParams }: { searchParams: SearchParams }) {
  return (
    <div className="mx-auto max-w-[1360px] px-4 pb-8 pt-7 sm:px-6">
      <Suspense fallback={<BoardSkeleton />}>
        <Board searchParams={searchParams} />
      </Suspense>
      <ListMemory />
    </div>
  );
}

async function Board({ searchParams }: { searchParams: SearchParams }) {
  await connection(); // request-time on purpose: the preference cookie, and "posted 3 days ago"
  const forYou = await forYouPref();
  const f = parseJobFilters(await searchParams, await preferredCountry(), forYou);
  let data: JobsPage;
  try {
    data = await api.jobs(f, PAGE); // one call: the page, the country counts and all three view totals
  } catch (e) {
    return <ErrorPanel title="Couldn’t load jobs" message={e instanceof ApiError ? e.message : "Something went wrong."} />;
  }
  const modeTotals = data.totals;
  const go = (change: Partial<JobFilters>) => jobsHref({ ...f, page: 1, job: null, ...change });
  // Signed-in visitors: which of these roles they saved or hid, and their alerts (small private calls).
  const [viewer, newSince] = await Promise.all([getViewer(), lastVisitSince()]);
  const [marks, alerts] = viewer
    ? await Promise.all([
        data.items.length
          ? userApi<Marks>(viewer, "GET", `/me/marks?jobs=${data.items.map((j) => j.id).join(",")}`).catch(() => EMPTY_MARKS)
          : EMPTY_MARKS,
        userApi<Alert[]>(viewer, "GET", "/me/alerts").catch((): Alert[] => []),
      ])
    : [EMPTY_MARKS, [] as Alert[]];
  const search = alertFilters(f);
  const alertOn = alerts.some((a) => sameSearch(a, search));
  const isNew = (j: Job) => !f.since && newSince !== null && Date.parse(j.first_seen) > newSince;
  const hiddenOnPage = data.items.filter((j) => marks.hidden.includes(j.id)).length;
  const items = data.items.filter((j) => !marks.hidden.includes(j.id));
  const showPartners = await partnersOn();
  const controls = (j: Job) => ({
    ...(authConfigured
      ? {
          save: <SaveJobButton key={`save-${j.id}`} jobId={j.id} saved={marks.saved[j.id] ?? null} signedIn={Boolean(viewer)} />,
          hide: <HideJobButton jobId={j.id} signedIn={Boolean(viewer)} />,
        }
      : {}),
    // The moment someone is about to apply: something they'll need for the move.
    partner: showPartners ? (
      <PartnerCard partner={pickPartner(j.countries, j.id)} placement="job_preview" country={j.countries[0]} />
    ) : undefined,
  });
  const selected = items.find((j) => j.id === f.job) ?? items[0] ?? null;
  const newOnPage = items.filter(isNew).length;
  const companyName = f.company ? (data.items[0]?.company.name ?? null) : null;
  const first = (data.page - 1) * PAGE + 1;

  // With a "For you" choice saved, "Any" has to say so explicitly (role=all), or the choice comes back.
  const rail = <Rail f={f} data={data} modeTotals={modeTotals} go={go} anyRole={forYou.role ? "all" : ""} anyLevel={forYou.level ? "all" : ""} />;
  return (
    <>
      <SearchBar f={f} />

      <div className="mt-7 flex flex-wrap items-baseline justify-between gap-3">
        <h1 className="font-serif text-[1.75rem] font-normal tracking-[-0.015em] sm:text-[2.15rem]">
          <span className="font-mono text-[1.5rem] font-medium tracking-[-0.02em] sm:text-[1.75rem]">{formatNumber(data.total)}</span>{" "}
          {data.total === 1 ? "role" : "roles"}
          {f.country ? ` in ${countryInText(f.country)}` : ""}
          {companyName && f.company && (
            <>
              {" "}at{" "}
              <Link href={companyHref(f.company, companyName)} className="underline decoration-border-strong underline-offset-4 hover:text-accent">
                {companyName}
              </Link>
            </>
          )}
        </h1>
        <div className="text-[13px] text-muted">
          <JobsKeys />
          Newest first
          {f.company && (
            <>
              {" · "}
              <Link href={go({ company: null })} className="font-semibold text-accent hover:underline" scroll={false}>
                All companies
              </Link>
            </>
          )}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px]">
        {f.since ? (
          <p className="rounded-full bg-accent-soft px-3.5 py-1.5 font-medium text-accent">
            Only roles new since {formatDate(f.since)}.{" "}
            <Link href={go({ since: "" })} scroll={false} className="font-semibold underline underline-offset-2">Show all</Link>
          </p>
        ) : newOnPage > 0 && newSince !== null ? (
          <Link href={go({ since: new Date(newSince).toISOString() })} scroll={false} className="font-semibold text-accent hover:underline">
            New since your last visit: show only those
          </Link>
        ) : null}
        <ForYouCard initial={forYou} />
        <JobsMemory />
        {authConfigured && !f.company && <AlertButton key={JSON.stringify(search)} filters={search} alertOn={alertOn} signedIn={Boolean(viewer)} />}
      </div>

      <details className="group mt-4 rounded-xl border border-border bg-surface lg:hidden">
        <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 text-sm font-semibold [&::-webkit-details-marker]:hidden">
          Filters
          <span className="text-xs font-normal text-muted">
            {SPONSORSHIP.find((s) => s.key === f.sponsorship)?.label}
            {f.role ? ` · ${roleLabel(f.role)}` : ""}
            {f.level ? ` · ${levelLabel(f.level)}` : ""}
            {f.tech ? ` · ${f.tech === "tech" ? "Tech" : segmentShort(f.tech)}` : ""}
            {f.remote ? " · Remote" : ""}
            {f.relocation ? " · Relocation" : ""}
          </span>
        </summary>
        <div className="border-t border-border px-4 py-5">{rail}</div>
      </details>

      <div className="mt-5 flex flex-wrap items-start gap-6">
        <aside aria-label="Filters" className="hidden w-[240px] shrink-0 lg:block">
          {rail}
        </aside>

        <section aria-label="Results" className="min-w-0 flex-[999_1_440px]">
          {hiddenOnPage > 0 && (
            <p className="mb-2 text-[13px] text-muted">
              {hiddenOnPage} {hiddenOnPage === 1 ? "role" : "roles"} you marked “Not interested” {hiddenOnPage === 1 ? "is" : "are"} hidden.{" "}
              <Link href="/saved?tab=hidden" className="font-semibold text-accent hover:underline">Manage</Link>
            </p>
          )}
          {items.length ? (
            <ol className="flex flex-col gap-2">
              {listRows(items, f).map((row, i) => row.kind === "more" ? (
                <li key={`more-${row.company.id}-${i}`}>
                  <Link href={go({ company: row.company.id })} scroll={false} className="flex items-center justify-between gap-3 rounded-xl border border-dashed border-border-strong px-4 py-2.5 text-[13px] text-muted hover:border-fg/40 hover:text-fg">
                    <span>+{row.n} more from <span className="font-semibold text-fg">{row.company.name}</span> on this page</span>
                    <span className="font-semibold text-accent">See all their roles →</span>
                  </Link>
                </li>
              ) : ((j) => (
                <Fragment key={j.id}>
                {showPartners && i === LIST_PARTNER_AT && items.length > LIST_PARTNER_AT + 2 && (
                  <li>
                    <PartnerCard partner={pickPartner(f.country ? [f.country] : [], data.page)} placement="jobs_list" country={f.country} variant="row" />
                  </li>
                )}
                <li>
                  <JobRow job={j} href={jobsHref({ ...f, job: j.id })} selected={selected?.id === j.id} saved={Boolean(marks.saved[j.id])} isNew={isNew(j)} />
                  {f.job === j.id && (
                    <div className="mt-2 rounded-xl border border-border bg-surface p-4 xl:hidden">
                      <JobPreview job={j} compact {...controls(j)} />
                    </div>
                  )}
                </li>
                </Fragment>
              ))(row.job))}
            </ol>
          ) : (
            <div className="rounded-2xl border border-dashed border-border-strong px-6 py-14 text-center">
              <p className="font-serif text-2xl">No roles match.</p>
              <p className="mx-auto mt-2 max-w-sm text-sm text-muted">Try another country or a broader search.</p>
              {f.sponsorship !== "any" && (
                <Link href={go({ sponsorship: "any" })} className="mt-5 inline-flex h-10 items-center rounded-full bg-fg px-5 text-sm font-semibold text-bg hover:opacity-90">
                  Show all roles
                </Link>
              )}
            </div>
          )}

          {data.pages > 1 && (
            <nav aria-label="Pages" className="mt-5 flex flex-wrap items-center justify-between gap-3 text-[13px] text-muted">
              <span className="tabular-nums">
                Showing {formatNumber(first)}–{formatNumber(first + data.items.length - 1)} of {formatNumber(data.total)}
              </span>
              <span className="flex gap-2">
                {data.page > 1 && (
                  <Link href={jobsHref({ ...f, job: null, page: data.page - 1 })} className="inline-flex h-9 items-center rounded-full border border-border-strong bg-surface px-4 font-semibold text-fg hover:border-fg/40">
                    Previous
                  </Link>
                )}
                {data.page < data.pages && (
                  <Link href={jobsHref({ ...f, job: null, page: data.page + 1 })} className="inline-flex h-9 items-center rounded-full border border-border-strong bg-surface px-4 font-semibold text-fg hover:border-fg/40">
                    Next page
                  </Link>
                )}
              </span>
            </nav>
          )}
        </section>

        {selected && (
          <div className="sticky top-[92px] hidden w-[440px] shrink-0 xl:block">
            <JobPreview job={selected} {...controls(selected)} />
          </div>
        )}
      </div>

      {data.page === 1 && !f.company && !f.q && (
        <Suspense fallback={null}>
          <Elsewhere country={f.country} tech={f.tech} />
        </Suspense>
      )}
    </>
  );
}

function SearchBar({ f }: { f: JobFilters }) {
  return (
    <form action="/jobs" method="get" role="search" className="flex max-w-[720px] flex-wrap items-center gap-2 rounded-2xl border border-border-strong bg-surface p-1.5 sm:h-14 sm:flex-nowrap sm:rounded-full sm:pl-5">
      <svg className="hidden shrink-0 text-muted sm:block" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
        <circle cx="11" cy="11" r="7" />
        <path d="m20 20-3.5-3.5" />
      </svg>
      <label className="min-w-0 flex-[999_1_200px]">
        <span className="sr-only">Role or company</span>
        <input name="q" defaultValue={f.q} placeholder="Role or company" className="h-11 w-full bg-transparent px-3 text-base text-fg outline-none placeholder:text-muted sm:px-1" />
      </label>
      <label className="flex-[1_1_150px] sm:flex-none sm:border-l sm:border-border sm:pl-3">
        <span className="sr-only">Country</span>
        <select name="country" defaultValue={f.country || "all"} className="h-11 w-full cursor-pointer bg-transparent px-3 text-sm font-medium text-fg outline-none sm:w-auto sm:px-1">
          <option value="all">Anywhere</option>
          {JOB_COUNTRIES.map((c) => (
            <option key={c} value={c}>
              {countryName(c)}
            </option>
          ))}
        </select>
      </label>
      {f.tech && <input type="hidden" name="tech" value={f.tech === "tech" ? "1" : f.tech} />}
      {f.sponsorship !== "likely" && <input type="hidden" name="sponsor" value={f.sponsorship} />}
      {f.remote && <input type="hidden" name="remote" value="1" />}
      {f.relocation && <input type="hidden" name="relocation" value="1" />}
      {f.role && <input type="hidden" name="role" value={f.role} />}
      {f.level && <input type="hidden" name="level" value={f.level} />}
      {f.company && <input type="hidden" name="company" value={f.company} />}
      <button type="submit" className="h-11 flex-[1_0_auto] rounded-full bg-accent px-6 text-sm font-semibold text-accent-fg hover:opacity-90 sm:flex-none">
        Search
      </button>
    </form>
  );
}

const option = (on: boolean) =>
  `flex gap-2.5 rounded-[10px] border px-3 py-2.5 transition-colors ${on ? "border-accent bg-surface" : "border-transparent hover:bg-surface/70"}`;

function Radio({ on }: { on: boolean }) {
  return (
    <span aria-hidden="true" className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border-[1.5px] ${on ? "border-accent" : "border-border-strong"}`}>
      {on && <span className="h-2 w-2 rounded-full bg-accent" />}
    </span>
  );
}

function Check({ on }: { on: boolean }) {
  return (
    <span aria-hidden="true" className={`flex h-4 w-4 shrink-0 items-center justify-center rounded border-[1.5px] ${on ? "border-accent bg-accent text-accent-fg" : "border-border-strong"}`}>
      {on && (
        <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.5" aria-hidden="true"><path d="m5 12 5 5 9-10" /></svg>
      )}
    </span>
  );
}

/** Filters as links: each one is a shareable URL, and nothing needs JavaScript. */
function Rail({ f, data, modeTotals, go, anyRole, anyLevel }: {
  f: JobFilters; data: JobsPage; modeTotals: Partial<Record<JobSponsorship, number>>; go: (c: Partial<JobFilters>) => string;
  anyRole: string; anyLevel: string;
}) {
  const isAny = (v: string) => v === "" || v === "all";
  return (
    <div className="flex flex-col gap-7">
      <nav aria-label="Sponsorship">
        <h2 className="eyebrow text-muted">Sponsorship</h2>
        <ul className="mt-2.5 flex flex-col gap-1">
          {SPONSORSHIP.map((s) => {
            const on = f.sponsorship === s.key;
            return (
              <li key={s.key}>
                <Link href={go({ sponsorship: s.key })} scroll={false} aria-current={on ? "true" : undefined} className={option(on)}>
                  <Radio on={on} />
                  <span className="flex-1">
                    <span className="flex justify-between gap-2 text-sm font-semibold">
                      {s.label}
                      <span className="font-mono text-xs font-normal text-muted">{formatNumber(modeTotals[s.key] ?? 0)}</span>
                    </span>
                    <span className="mt-0.5 block text-xs leading-snug text-muted">{s.hint}</span>
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <nav aria-label="Country">
        <h2 className="eyebrow text-muted">Country</h2>
        <ul className="mt-2.5 flex flex-col gap-0.5">
          {["", ...JOB_COUNTRIES].map((c) => {
            const on = f.country === c;
            const n = c ? data.countries[c] : null;
            return (
              <li key={c || "all"}>
                <Link href={go({ country: c })} scroll={false} aria-current={on ? "true" : undefined} className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm ${on ? "font-semibold" : "hover:bg-surface/70"}`}>
                  <Radio on={on} />
                  <span className="flex-1">{c ? countryName(c) : "Anywhere"}</span>
                  {n !== null && <span className="font-mono text-xs text-muted">{formatNumber(n ?? 0)}</span>}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <nav aria-label="Kind of company">
        <h2 className="eyebrow text-muted">Kind of company</h2>
        <ul className="mt-2.5 flex flex-col gap-0.5">
          {SEGMENTS.map((s) => {
            const on = f.tech === s.key;
            return (
              <li key={s.key}>
                <Link href={go({ tech: on ? "" : s.key })} scroll={false} aria-pressed={on} className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm hover:bg-surface/70">
                  <Check on={on} />
                  {s.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <nav aria-label="Role">
        <h2 className="eyebrow text-muted">Role</h2>
        <ul className="mt-2.5 flex flex-col gap-0.5">
          {[{ key: anyRole, label: "Any role" }, ...ROLE_TYPES].map((r) => {
            const on = isAny(r.key) ? isAny(f.role) : f.role === r.key;
            return (
              <li key={r.key || "any"}>
                <Link href={go({ role: r.key })} scroll={false} aria-current={on ? "true" : undefined} className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm ${on ? "font-semibold" : "hover:bg-surface/70"}`}>
                  <Radio on={on} />
                  {r.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <nav aria-label="Level">
        <h2 className="eyebrow text-muted">Level</h2>
        <ul className="mt-2.5 flex flex-col gap-0.5">
          {[{ key: anyLevel, label: "Any level" }, ...LEVELS].map((l) => {
            const on = isAny(l.key) ? isAny(f.level) : f.level === l.key;
            return (
              <li key={l.key || "any"}>
                <Link href={go({ level: l.key })} scroll={false} aria-current={on ? "true" : undefined} className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm ${on ? "font-semibold" : "hover:bg-surface/70"}`}>
                  <Radio on={on} />
                  {l.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <nav aria-label="Work">
        <h2 className="eyebrow text-muted">Work</h2>
        <ul className="mt-2.5 flex flex-col gap-0.5">
          <li>
            <Link href={go({ remote: !f.remote })} scroll={false} aria-pressed={f.remote} className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm hover:bg-surface/70">
              <Check on={f.remote} />
              Remote
            </Link>
          </li>
          <li>
            <Link href={go({ relocation: !f.relocation })} scroll={false} aria-pressed={f.relocation} className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm hover:bg-surface/70">
              <Check on={f.relocation} />
              Relocation support
            </Link>
          </li>
        </ul>
      </nav>
    </div>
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
    <section aria-labelledby="elsewhere-heading" className="mt-16 border-t border-border pt-12">
      <h2 id="elsewhere-heading" className="font-serif text-[1.75rem] font-normal tracking-[-0.015em] sm:text-[2.15rem]">
        Hiring on their own careers sites
      </h2>
      <p className="mt-2 max-w-2xl text-sm text-muted">
        These employers can sponsor{country ? ` in ${countryInText(country)}` : ""} but don’t publish a job feed we can read. Biggest US sponsors first.
      </p>
      <ul className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {shown.map((c) => (
          <CareersCard key={c.id} site={c} />
        ))}
      </ul>
      {rest.length > 0 && (
        <details className="group mt-3">
          <summary className="cursor-pointer list-none text-sm font-semibold text-accent [&::-webkit-details-marker]:hidden">{rest.length} more</summary>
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
    <li className="flex items-center gap-3 rounded-xl border border-border bg-surface px-4 py-3">
      <Monogram name={c.name} size="sm" />
      <div className="min-w-0 flex-1">
        <Link href={companyHref(c.id, c.name)} className="block truncate font-semibold hover:text-accent">
          {c.name}
        </Link>
        <p className="truncate font-mono text-[11px] text-muted">
          {[c.countries.map(countryShort).join(" · "), c.us_hires ? `${formatNumber(c.us_hires)} US hires` : null].filter(Boolean).join(" · ")}
        </p>
      </div>
      <a href={c.careers_url} target="_blank" rel="noopener" className="shrink-0 text-sm font-semibold text-accent hover:underline">
        Careers ↗<span className="sr-only"> at {c.name} (opens in a new tab)</span>
      </a>
    </li>
  );
}

function BoardSkeleton() {
  return (
    <div aria-hidden="true">
      <div className="h-14 max-w-[720px] animate-pulse rounded-full bg-subtle" />
      <div className="mt-8 h-9 w-80 max-w-full animate-pulse rounded-lg bg-subtle" />
      <div className="mt-6 flex gap-6">
        <div className="hidden h-96 w-[240px] animate-pulse rounded-xl bg-subtle lg:block" />
        <div className="flex-1 space-y-2">
          {[0, 1, 2, 3, 4].map((i) => (
            <div key={i} className="h-[104px] animate-pulse rounded-xl border border-border bg-surface" />
          ))}
        </div>
        <div className="hidden h-[520px] w-[440px] animate-pulse rounded-2xl border border-border bg-surface xl:block" />
      </div>
    </div>
  );
}
