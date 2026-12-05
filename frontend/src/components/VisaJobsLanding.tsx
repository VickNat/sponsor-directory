import { cacheLife } from "next/cache";
import Link from "next/link";
import { notFound } from "next/navigation";

import { Monogram } from "@/components/Monogram";
import { api, type Job } from "@/lib/api";
import { countryShort, formatNumber } from "@/lib/format";
import { jobsHref, parseJobFilters, postedAgo } from "@/lib/jobs";
import { LANDING_COUNTRIES, landingCountry, landingHref, landingRole } from "@/lib/landing";
import { levelLabel, ROLE_TYPES } from "@/lib/roles";
import { companyHref, jobHref } from "@/lib/slug";

type Data = { total: number; offered: number; items: (Job & { ago: string })[] };

/** Live numbers, baked into the page and refreshed hourly (the API's CDN keeps this cheap). */
async function landingJobs(country: string, role: string): Promise<Data | null> {
  "use cache";
  const f = { ...parseJobFilters({}), country, role, page: 1 };
  try {
    const page = await api.jobs(f, 50);
    cacheLife("hours");
    // "3 days ago" is worked out here, inside the hourly cache, not while the page prerenders.
    return { total: page.total, offered: page.totals.offered ?? 0, items: page.items.map((j) => ({ ...j, ago: postedAgo(j.posted_at) })) };
  } catch {
    cacheLife("minutes");
    return null;
  }
}

export function landingTitle(countrySlug: string, roleSlug?: string): string | null {
  const c = landingCountry(countrySlug);
  const r = roleSlug ? landingRole(roleSlug) : null;
  if (!c || (roleSlug && !r)) return null;
  return r ? `${r.label} jobs with visa sponsorship in ${c.name}` : `Jobs with visa sponsorship in ${c.name}`;
}

/** /visa-sponsorship-jobs/uk and /visa-sponsorship-jobs/uk/software-engineering. */
export async function VisaJobsLanding({ countrySlug, roleSlug }: { countrySlug: string; roleSlug?: string }) {
  const c = landingCountry(countrySlug);
  const r = roleSlug ? landingRole(roleSlug) : null;
  if (!c || (roleSlug && !r)) notFound();
  const title = landingTitle(countrySlug, roleSlug)!;
  const data = await landingJobs(c.code, r?.key ?? "");
  const allHref = jobsHref({ country: c.code, role: r?.key ?? "" });
  const companies = new Map<number, { name: string; n: number }>();
  for (const j of data?.items ?? []) {
    const e = companies.get(j.company.id) ?? { name: j.company.name, n: 0 };
    e.n += 1;
    companies.set(j.company.id, e);
  }
  const topCompanies = [...companies.entries()].sort((a, b) => b[1].n - a[1].n).slice(0, 10);
  const what = r ? `${r.label} roles` : "roles";

  return (
    <article className="mx-auto max-w-[1000px] px-4 pb-16 pt-12 sm:px-6 sm:pt-16">
      <p className="eyebrow text-accent">Visa sponsorship · {c.short}</p>
      <h1 className="mt-3 max-w-[820px] font-serif text-[2.4rem] font-normal leading-[1.06] tracking-[-0.02em] sm:text-[3.4rem]">{title}</h1>
      <p className="mt-5 max-w-[680px] text-lg leading-relaxed text-muted">
        {data ? (
          <>
            <strong className="text-fg">{formatNumber(data.total)}</strong> open {what} in {c.name} at employers licensed to sponsor
            work visas there
            {data.offered ? <>, including <strong className="text-fg">{formatNumber(data.offered)}</strong> whose posting says it sponsors</> : null}.
            Every role comes from the employer’s own job board and is checked daily against official sponsor records.
          </>
        ) : (
          <>Open {what} in {c.name} at employers licensed to sponsor work visas, checked daily against official sponsor records.</>
        )}
      </p>
      <Link href={allHref} className="mt-6 inline-flex h-12 items-center rounded-full bg-accent px-6 font-semibold text-accent-fg hover:opacity-90">
        See all {data ? formatNumber(data.total) : ""} {what}
      </Link>

      {data && data.items.length > 0 && (
        <section aria-labelledby="latest-h" className="mt-12">
          <h2 id="latest-h" className="font-serif text-[1.8rem] font-normal">Latest roles</h2>
          <ul className="mt-4 divide-y divide-border rounded-2xl border border-border bg-surface">
            {data.items.slice(0, 20).map((j) => (
              <li key={j.id} className="flex items-center gap-3.5 px-4 py-3.5">
                <Monogram name={j.company.name} size="sm" />
                <div className="min-w-0 flex-1">
                  <Link href={jobHref(j.id, j.title, j.company.name)} className="font-semibold hover:text-accent">{j.title}</Link>
                  <p className="truncate text-[13px] text-muted">
                    {j.company.name} · {j.location || j.countries.map(countryShort).join(", ")}
                    {j.level && j.level !== "mid" ? ` · ${levelLabel(j.level)}` : ""}
                  </p>
                </div>
                <span className="shrink-0 text-xs text-muted">{j.ago}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {topCompanies.length > 0 && (
        <section aria-labelledby="companies-h" className="mt-12">
          <h2 id="companies-h" className="font-serif text-[1.8rem] font-normal">Sponsors hiring now</h2>
          <ul className="mt-4 flex flex-wrap gap-2">
            {topCompanies.map(([id, e]) => (
              <li key={id}>
                <Link href={companyHref(id, e.name)} className="inline-flex items-center gap-2 rounded-full border border-border-strong bg-surface px-3.5 py-1.5 text-sm font-medium hover:border-fg/40">
                  {e.name}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <nav aria-labelledby="related-h" className="mt-14 border-t border-border pt-8 text-sm">
        <h2 id="related-h" className="eyebrow text-muted">More searches</h2>
        <div className="mt-4 grid gap-6 sm:grid-cols-2">
          <ul className="space-y-2">
            {ROLE_TYPES.filter((x) => x.key !== r?.key).map((x) => (
              <li key={x.key}>
                <Link href={landingHref(c.code, x.key)!} className="text-accent hover:underline">{x.label} jobs in {c.short}</Link>
              </li>
            ))}
          </ul>
          <ul className="space-y-2">
            {LANDING_COUNTRIES.filter((x) => x.code !== c.code).map((x) => (
              <li key={x.code}>
                <Link href={landingHref(x.code, r?.key)!} className="text-accent hover:underline">
                  {r ? `${r.label} jobs` : "Visa sponsorship jobs"} in {x.short}
                </Link>
              </li>
            ))}
            {r && (
              <li>
                <Link href={landingHref(c.code)!} className="text-accent hover:underline">All visa sponsorship jobs in {c.short}</Link>
              </li>
            )}
          </ul>
        </div>
      </nav>
    </article>
  );
}

export function LandingSkeleton() {
  return (
    <div className="mx-auto max-w-[1000px] px-4 pt-16 sm:px-6" aria-hidden="true">
      <div className="h-14 w-3/4 animate-pulse rounded-xl bg-subtle" />
      <div className="mt-6 h-20 max-w-[680px] animate-pulse rounded-xl bg-subtle" />
      <div className="mt-12 h-96 animate-pulse rounded-2xl bg-subtle" />
    </div>
  );
}
