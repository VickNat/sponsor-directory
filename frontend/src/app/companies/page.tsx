import type { Metadata } from "next";
import { Suspense } from "react";

import { ListMemory } from "@/components/BackLink";
import { CountryChips, ResultsToolbar, TechChips } from "@/components/Directory";
import { ErrorPanel, Results, ResultsSkeleton } from "@/components/Results";
import { RouteGlossary } from "@/components/RouteInfo";
import { SearchBox } from "@/components/SearchBox";
import { api, ApiError } from "@/lib/api";
import { byCountryOrder, countryShort, formatDate, parseFilters } from "@/lib/format";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

// Filtered views (?tech=1, ?country=GB...) are the same page to search engines.
export const metadata: Metadata = {
  title: "Companies that can sponsor visas",
  description:
    "Every employer licensed to sponsor work visas in the UK, the Netherlands and Denmark, plus US H-1B sponsors, merged into one directory.",
  alternates: { canonical: "/companies" },
};

// The hero text is a static shell. Everything that depends on the request (the search box's
// value, live counts, results) streams in inside <Suspense>.
export default function Companies({ searchParams }: { searchParams: SearchParams }) {
  return (
    <div className="mx-auto max-w-[1200px] px-4 sm:px-6">
      <section className="pb-10 pt-12 sm:pt-16">
        <p className="eyebrow text-accent">Companies</p>
        <h1 className="mt-3 max-w-3xl font-serif text-[2.6rem] font-normal leading-[1.04] tracking-[-0.02em] text-fg sm:text-6xl">
          Employers licensed to sponsor visas.
        </h1>
        <p className="mt-4 max-w-xl text-lg leading-relaxed text-muted">
          Official registers and US H-1B data, merged into one company per employer.
        </p>
        <div className="mt-8 max-w-2xl space-y-5">
          <Suspense fallback={<HeroControlsFallback />}>
            <HeroControls searchParams={searchParams} />
          </Suspense>
        </div>
        <Suspense fallback={<p className="mt-8 h-5" aria-hidden="true" />}>
          <Freshness />
        </Suspense>
      </section>

      <Suspense fallback={<ResultsSkeleton />}>
        <Directory searchParams={searchParams} />
      </Suspense>

      <RouteGlossary />
      <ListMemory />
    </div>
  );
}

async function HeroControls({ searchParams }: { searchParams: SearchParams }) {
  const filters = parseFilters(await searchParams);
  const sectors = await api.sectors().catch(() => null);
  return (
    <>
      <SearchBox filters={filters} />
      <CountryChips filters={filters} />
      <TechChips filters={filters} sectors={sectors} />
    </>
  );
}

function HeroControlsFallback() {
  return (
    <div aria-hidden="true" className="space-y-5">
      <div className="h-14 rounded-2xl border border-border bg-surface" />
      <div className="flex gap-2">
        {[7, 7.5, 5.5, 8].map((w) => (
          <div key={w} className="h-10 rounded-full border border-border bg-surface" style={{ width: `${w}rem` }} />
        ))}
      </div>
    </div>
  );
}

/** "Registers checked daily: UK 27 Nov · NL 3 Nov · DK 21 Oct · US FY2026" */
async function Freshness() {
  const [registers, overview] = await Promise.allSettled([api.sources(), api.overview()]);
  const sources = registers.status === "fulfilled" ? [...registers.value].sort((a, b) => byCountryOrder(a.country, b.country)) : [];
  const usYear = overview.status === "fulfilled" ? overview.value.us_year : null;
  if (!sources.length && !usYear) return null;
  return (
    <p className="mt-8 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
      <span className="inline-flex items-center gap-2">
        <span className="h-1.5 w-1.5 rounded-full bg-positive" aria-hidden="true" />
        Registers checked daily
      </span>
      {sources.map((s) => {
        const at = s.published_at ?? s.checked_at;
        const when = at ? formatDate(at) : "not loaded";
        return (
          <span key={s.source} className="tabular-nums">
            <span className="text-fg">{countryShort(s.country)}</span> {when.replace(/ \d{4}$/, "")}
          </span>
        );
      })}
      {usYear && (
        <span>
          <span className="text-fg">US</span> FY{usYear}
        </span>
      )}
    </p>
  );
}

async function Directory({ searchParams }: { searchParams: SearchParams }) {
  const filters = parseFilters(await searchParams);
  const [stats, overview, notable, sectors] = await Promise.allSettled([
    api.stats(), api.overview(), api.notableTotal(), api.sectors(),
  ]);
  if (stats.status === "rejected") {
    const e = stats.reason;
    return <ErrorPanel message={e instanceof ApiError ? e.message : "The API is unavailable."} />;
  }
  return (
    <div className="space-y-5">
      <ResultsToolbar
        filters={filters}
        stats={stats.value}
        sectors={sectors.status === "fulfilled" ? sectors.value : null}
        usYear={overview.status === "fulfilled" ? overview.value.us_year : null}
        totals={{
          all: overview.status === "fulfilled" ? overview.value.total : null,
          notable: notable.status === "fulfilled" ? notable.value : null,
        }}
      />
      <Suspense key={JSON.stringify(filters)} fallback={<ResultsSkeleton />}>
        <Results filters={filters} />
      </Suspense>
    </div>
  );
}
