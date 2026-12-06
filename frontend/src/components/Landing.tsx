import Link from "next/link";
import { cacheLife } from "next/cache";

import { ListMemory } from "@/components/BackLink";
import { HeroTide } from "@/components/HeroTide";
import { Monogram } from "@/components/Monogram";
import { api, type CompanySummary, type Filters, type Job, type Source } from "@/lib/api";
import { byCountryOrder, countryInText, countryName, countryShort, formatDate, formatNumber, parseFilters, segmentShort } from "@/lib/format";
import { JOB_COUNTRIES, jobsHref, parseJobFilters } from "@/lib/jobs";
import { SOURCES } from "@/lib/routes";
import { companyHref } from "@/lib/slug";

const ROUTE_LINE: Record<string, string> = {
  GB: "Skilled Worker and Global Business Mobility",
  NL: "IND recognised sponsors",
  DK: "SIRI Fast-track certified",
  US: "H-1B employers",
};

const TRY = [
  { label: "Software engineer", q: "engineer" },
  { label: "Data", q: "data" },
  { label: "Product", q: "product" },
  { label: "Design", q: "design" },
];

type LandingData = {
  rolesAtSponsors: number | null;
  sayTheySponsor: number | null;
  licensedEmployers: number | null;
  newThisWeek: number | null;
  jobBoards: number | null; // companies whose own job boards we read (with open roles)
  ukShare: { says: number; total: number } | null; // UK roles that say they sponsor, of all UK roles
  rolesByCountry: Record<string, number>;
  says: { total: number; items: Job[] } | null;
  companies: CompanySummary[];
  registers: Source[];
  usYear: number | null;
};

/**
 * Everything the home page shows, for one "Working in" country ("" = anywhere), in one cached
 * call. Cached, it is baked into the prerendered page and refreshed in the background every hour,
 * so visitors never wait on the API. If a call fails the result is kept for a minute only, so a
 * blip doesn't stick for an hour.
 */
async function landingData(country: string): Promise<LandingData> {
  "use cache";
  const base = parseJobFilters({});
  const companyFilters: Filters = { ...parseFilters({}), countries: country ? [country] : [], sort: "roles" };
  const [likely, offered, overview, fresh, sources, says, companies, anyRole, ukAll, offeredHere] = await Promise.allSettled([
    api.jobs(base, 1),
    api.jobs({ ...base, sponsorship: "offered" }, 1),
    api.overview(),
    api.newSponsors(7, "", 1),
    api.sources(),
    // Each employer's newest such role: four employers, not one busy one four times.
    api.jobs({ ...base, sponsorship: "offered", country }, 4, true),
    api.companies(companyFilters, 4),
    api.jobs({ ...base, sponsorship: "any" }, 1),
    api.jobs({ ...base, sponsorship: "any", country: "GB" }, 1),
    api.jobs({ ...base, sponsorship: "offered", country }, 1), // the full count for "See all N roles"
  ]);
  const all = [likely, offered, overview, fresh, sources, says, companies, anyRole, ukAll, offeredHere];
  if (all.some((r) => r.status === "rejected")) cacheLife("minutes");
  else cacheLife("hours");
  const ok = <T,>(r: PromiseSettledResult<T>) => (r.status === "fulfilled" ? r.value : null);
  return {
    rolesAtSponsors: ok(likely)?.total ?? null,
    sayTheySponsor: ok(offered)?.total ?? null,
    licensedEmployers: ok(overview)?.total ?? null,
    newThisWeek: ok(fresh)?.total ?? null,
    jobBoards: ok(anyRole)?.employers ?? null,
    ukShare: ok(ukAll) && ok(ukAll)!.total ? { says: ok(ukAll)!.totals.offered ?? 0, total: ok(ukAll)!.total } : null,
    rolesByCountry: ok(likely)?.countries ?? {},
    says: ok(says) && ok(offeredHere) ? { total: ok(offeredHere)!.total, items: ok(says)!.items } : null,
    companies: ok(companies)?.items ?? [],
    registers: [...(ok(sources) ?? [])].sort((a, b) => byCountryOrder(a.country, b.country)),
    usYear: ok(overview)?.us_year ?? null,
  };
}

/** The home page for one "Working in" country ("" = anywhere). Fully prerendered. */
export async function Landing({ country }: { country: string }) {
  const d = await landingData(country);
  const where = country ? ` in ${countryInText(country)}` : "";
  return (
    <>
      <div className="relative overflow-hidden">
        <HeroTide />
        <section className="relative mx-auto flex max-w-[1200px] flex-wrap items-end gap-x-14 gap-y-10 px-4 pb-28 pt-14 sm:px-6 sm:pb-36 sm:pt-24">
          <div className="min-w-0 flex-[999_1_600px]">
            <h1 className="max-w-[46rem] font-serif text-[2.75rem] font-normal leading-[1.02] tracking-[-0.025em] text-fg sm:text-[4.5rem]">
              Find work abroad, <em className="text-accent">with an employer that can sponsor you.</em>
            </h1>
            <p className="mt-5 max-w-[35rem] text-lg text-muted">
              Jobs from companies’ own job boards, checked daily against the official registers of licensed visa sponsors.
            </p>
            <HeroSearch country={country} />
          </div>
          <Today d={d} />
        </section>
      </div>

      <section aria-labelledby="dest-h" className="mx-auto max-w-[1200px] px-4 pb-20 sm:px-6">
        <div className="flex flex-wrap items-baseline justify-between gap-4">
          <h2 id="dest-h" className="font-serif text-[2rem] font-normal tracking-[-0.015em] sm:text-[2.15rem]">
            Where do you want to work?
          </h2>
          <span className="text-[13px] text-muted">Roles at employers licensed to sponsor there</span>
        </div>
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {JOB_COUNTRIES.map((c) => (
            <Link
              key={c}
              href={jobsHref({ country: c })}
              className={`group flex flex-col gap-7 rounded-[14px] border bg-surface p-5 transition-colors hover:border-fg/40 ${country === c ? "border-accent" : "border-border"}`}
            >
              <span className="flex items-center justify-between">
                <span className="rounded-md border border-fg px-2 py-0.5 font-mono text-[13px] font-medium">{c}</span>
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="text-muted transition-transform group-hover:translate-x-0.5" aria-hidden="true">
                  <path d="M5 12h14M13 6l6 6-6 6" />
                </svg>
              </span>
              <span>
                <span className="block font-serif text-[1.65rem] leading-tight tracking-[-0.01em]">{countryName(c)}</span>
                <span className="mt-1.5 block text-[13px] text-muted">{ROUTE_LINE[c]}</span>
              </span>
              <span className="flex items-baseline gap-1.5">
                <span className="font-mono text-[22px] font-medium tabular-nums">{formatNumber(d.rolesByCountry[c] ?? 0)}</span>
                <span className="text-[13px] text-muted">open roles</span>
              </span>
            </Link>
          ))}
        </div>
      </section>

      {d.says && d.says.items.length > 0 && (
        <section aria-labelledby="says-h" className="border-y border-border bg-surface">
          <div className="mx-auto flex max-w-[1200px] flex-wrap gap-12 px-4 py-16 sm:px-6 sm:py-[72px]">
            <div className="max-w-[340px] flex-[1_1_280px]">
              <p className="eyebrow text-accent">In their own words</p>
              <h2 id="says-h" className="mt-3 font-serif text-[2rem] font-normal leading-[1.1] tracking-[-0.015em] sm:text-[2.15rem]">
                Roles that say they sponsor visas{where}
              </h2>
              <p className="mt-3.5 text-muted">We quote the posting, so you can see exactly what the employer said.</p>
              <Link href={jobsHref({ sponsorship: "offered", country })} className="mt-5 inline-flex items-center gap-2 font-semibold text-accent hover:underline">
                See all {formatNumber(d.says.total)} roles
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
              </Link>
            </div>
            <ol className="min-w-0 flex-[999_1_560px] border-t border-border">
              {d.says.items.map((j) => (
                <li key={j.id} className="flex gap-4 border-b border-border py-5">
                  <Monogram name={j.company.name} />
                  <div className="min-w-0">
                    <p className="text-[13px] text-muted">
                      <span className="font-semibold text-fg">{j.company.name}</span> · {j.location || j.countries.map(countryShort).join(", ")}
                      {j.posted_at && ` · ${formatDate(j.posted_at)}`}
                    </p>
                    <Link href={jobsHref({ sponsorship: "offered", country, job: j.id })} className="mt-0.5 block text-[17px] font-semibold tracking-[-0.005em] hover:text-accent">
                      {j.title}
                    </Link>
                    {j.sponsorship_note && <p className="mt-2 font-serif text-base italic text-fg-soft">“{j.sponsorship_note}”</p>}
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>
      )}

      {d.companies.length > 0 && (
        <section aria-labelledby="co-h" className="mx-auto max-w-[1200px] px-4 py-20 sm:px-6">
          <div className="flex flex-wrap items-baseline justify-between gap-4">
            <h2 id="co-h" className="font-serif text-[2rem] font-normal tracking-[-0.015em] sm:text-[2.15rem]">
              Sponsors hiring now{where}
            </h2>
            <Link href="/companies" className="text-sm font-semibold text-accent hover:underline">
              Browse all companies
            </Link>
          </div>
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {d.companies.map((c) => (
              <Link key={c.id} href={companyHref(c.id, c.name)} className="flex flex-col gap-5 rounded-[14px] border border-border bg-surface/60 p-5 transition-colors hover:border-fg/40">
                <span className="flex items-center gap-3">
                  <Monogram name={c.name} />
                  <span className="min-w-0">
                    <span className="block truncate font-semibold">{c.name}</span>
                    <span className="block text-[13px] text-muted">{segmentShort(c.segment) ?? c.sector ?? "Employer"}</span>
                  </span>
                </span>
                <span className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs text-fg-soft">{[...c.countries].sort(byCountryOrder).map(countryShort).join(" · ")}</span>
                  <span className="text-[13px] font-semibold text-accent">{formatNumber(c.open_roles)} roles</span>
                </span>
              </Link>
            ))}
          </div>
        </section>
      )}

      <section aria-label="Data sources" className="border-t border-border">
        <div className="mx-auto flex max-w-[1200px] flex-wrap items-center gap-x-8 gap-y-3 px-4 py-10 sm:px-6">
          <p className="eyebrow text-muted">Built on official data</p>
          {SOURCES.map((s) => (
            <a key={s.country} href={s.url} target="_blank" rel="noreferrer" className="text-sm text-fg-soft underline-offset-4 hover:text-fg hover:underline">
              {s.publisher.split(" (")[0]}
            </a>
          ))}
        </div>
      </section>
      <ListMemory />
    </>
  );
}

const field = "flex flex-col gap-0.5 rounded-[10px] px-4 py-2.5";

/** Role or company + country, straight to the jobs list. A plain GET form: works without JS. */
function HeroSearch({ country }: { country: string }) {
  return (
    <>
      <form
        action="/jobs"
        method="get"
        role="search"
        className="mt-9 flex max-w-[760px] flex-wrap gap-2 rounded-2xl border border-border-strong bg-surface p-2 shadow-[0_1px_0_rgba(21,23,26,0.04),0_12px_32px_-18px_rgba(21,23,26,0.25)]"
      >
        <label className={`${field} min-w-0 flex-[999_1_260px] focus-within:bg-subtle/60`}>
          <span className="text-xs font-semibold text-fg">Role or company</span>
          <input name="q" type="text" placeholder="e.g. Backend engineer, Stripe" className="w-full bg-transparent p-0 text-base text-fg outline-none placeholder:text-muted" />
        </label>
        <label className={`${field} flex-[1_1_190px] border-border sm:border-l`}>
          <span className="text-xs font-semibold text-fg">Country</span>
          <select name="country" defaultValue={country || "all"} className="w-full cursor-pointer bg-transparent p-0 text-base text-fg outline-none">
            <option value="all">Anywhere</option>
            {JOB_COUNTRIES.map((c) => (
              <option key={c} value={c}>
                {countryName(c)}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className="h-14 flex-[1_0_auto] rounded-[10px] bg-accent px-7 text-[15px] font-semibold text-accent-fg hover:opacity-90 sm:flex-none">
          Search jobs
        </button>
      </form>
      <p className="mt-3.5 text-[13px] text-muted">
        Try{" "}
        {TRY.map((t, i) => (
          <span key={t.q}>
            {i > 0 && (i === TRY.length - 1 ? " or " : ", ")}
            <Link href={jobsHref({ q: t.q, country })} className="text-fg underline underline-offset-[3px] hover:text-accent">
              {t.label}
            </Link>
          </span>
        ))}
        , or browse <Link href="/companies" className="text-fg underline underline-offset-[3px] hover:text-accent">companies</Link>
      </p>
    </>
  );
}

/** The instrument panel: why Landfall (the 8%), then what each number counts, said plainly. */
function Today({ d }: { d: LandingData }) {
  const n = (v: number | null) => (v === null ? "–" : formatNumber(v));
  const pct = d.ukShare ? Math.round((100 * d.ukShare.says) / d.ukShare.total) : null;
  const stats = [
    { label: "Open roles at sponsors", value: n(d.rolesAtSponsors), note: d.jobBoards ? `from ${formatNumber(d.jobBoards)} companies’ job boards` : "from companies’ job boards" },
    { label: "Say they sponsor", value: n(d.sayTheySponsor), note: "quoted from the posting" },
    { label: "Licensed sponsors", value: n(d.licensedEmployers), note: "on official registers (UK, NL, DK, US)" },
    { label: "New sponsors", value: n(d.newThisWeek), note: "added this week" },
  ];
  return (
    <aside data-tide-anchor aria-label="Today on Landfall" className="relative flex-[1_1_300px] rounded-2xl bg-ink p-6 text-ink-fg sm:max-w-[380px]">
      {pct !== null && d.ukShare && (
        <div className="border-b border-ink-border pb-5">
          <p className="font-mono text-[44px] font-medium leading-none tabular-nums text-[#7fd1b0]">{pct}%</p>
          <p className="mt-2 text-sm leading-snug">
            of UK roles at licensed sponsors say they sponsor in the posting ({formatNumber(d.ukShare.says)} of {formatNumber(d.ukShare.total)}).
            <span className="text-ink-muted"> Most say nothing, so we check every employer against the register.</span>
          </p>
        </div>
      )}
      <p className="eyebrow mt-5 text-ink-muted">Today on Landfall</p>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-4">
        {stats.map((s) => (
          <div key={s.label}>
            <dt className="text-xs text-ink-muted">{s.label}</dt>
            <dd className="mt-0.5 font-mono text-[22px] font-medium tabular-nums">{s.value}</dd>
            <dd className="text-[11px] leading-snug text-ink-muted">{s.note}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-5 flex flex-wrap gap-x-3.5 gap-y-1 border-t border-ink-border pt-4 font-mono text-[11px] text-ink-muted">
        <span className="sr-only">Registers last checked:</span>
        {d.registers.map((r, i) => {
          const at = r.published_at ?? r.checked_at;
          return (
            <span key={r.source}>
              {i === 0 && <span className="text-[#7fd1b0]" aria-hidden="true">● </span>}
              {countryShort(r.country)} {at ? formatDate(at).replace(/ \d{4}$/, "") : "–"}
            </span>
          );
        })}
        {d.usYear && <span>US FY{d.usYear}</span>}
      </p>
    </aside>
  );
}
