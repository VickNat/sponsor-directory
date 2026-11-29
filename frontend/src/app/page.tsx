import { connection } from "next/server";
import { Suspense } from "react";

import { ErrorPanel, Results, ResultsSkeleton } from "@/components/Results";
import { FilterBar } from "@/components/FilterBar";
import { ThemeToggle } from "@/components/ThemeToggle";
import { api, ApiError, type Changes, type CompanyListPage, type IngestionHealth, type SourceHealth } from "@/lib/api";
import { countryName, formatDate, formatNumber, isoDateDaysAgo, parseFilters } from "@/lib/format";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

// The header, scope banner and footer form a static shell. Everything that depends on the
// request (search params, live counts) streams in inside <Suspense>.
export default function Home({ searchParams }: { searchParams: SearchParams }) {
  return (
    <div className="mx-auto max-w-6xl px-4 pb-16 pt-8 sm:px-6">
      <header className="mb-6 flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg sm:text-3xl">Visa Sponsor Directory</h1>
          <p className="mt-1 text-sm text-muted">Companies that sponsor work visas in the UK, the Netherlands, Denmark and the US, from official government data.</p>
        </div>
        <ThemeToggle />
      </header>

      <Suspense fallback={<HeaderStatsSkeleton />}>
        <LiveHeaderStats />
      </Suspense>

      <p className="mb-6 flex items-start gap-2.5 rounded-lg border border-accent/30 bg-accent/5 px-4 py-3 text-sm text-fg">
        <svg className="mt-0.5 shrink-0 text-accent" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
          <circle cx="12" cy="12" r="10" />
          <path d="M12 16v-4M12 8h.01" />
        </svg>
        <span>
          <strong className="font-semibold">A sponsor directory, not a job board.</strong> A listing means a government register lists the company as a visa sponsor, or USCIS approved H-1B petitions it filed. It doesn’t mean the company is hiring.
        </span>
      </p>

      <Suspense fallback={<ResultsSkeleton />}>
        <Directory searchParams={searchParams} />
      </Suspense>

      <footer className="mt-12 border-t border-border pt-4 text-xs text-muted">
        Data from the UK, Dutch and Danish sponsor registers (refreshed daily) and the USCIS H-1B Employer Data Hub. Always confirm a company’s status with the official source before relying on it.
      </footer>
    </div>
  );
}

async function Directory({ searchParams }: { searchParams: SearchParams }) {
  const filters = parseFilters(await searchParams);
  const [stats, overview] = await Promise.allSettled([api.stats(), api.overview()]);
  if (stats.status === "rejected") {
    const e = stats.reason;
    return <ErrorPanel message={e instanceof ApiError ? e.message : "The API is unavailable."} />;
  }
  const usYear = overview.status === "fulfilled" ? overview.value.us_year : null;
  return (
    <>
      <div className="mb-5">
        <FilterBar filters={filters} stats={stats.value} usYear={usYear} />
      </div>
      <Suspense key={JSON.stringify(filters)} fallback={<ResultsSkeleton />}>
        <Results filters={filters} />
      </Suspense>
    </>
  );
}

async function LiveHeaderStats() {
  await connection(); // request time: the current date below must not be read during prerender
  const weekAgo = isoDateDaysAgo(7);
  const [overview, health, changes] = await Promise.allSettled([
    api.overview(),
    api.health(),
    api.changesSince(weekAgo),
  ]);
  return (
    <HeaderStats
      overview={overview.status === "fulfilled" ? overview.value : null}
      health={health.status === "fulfilled" ? health.value : null}
      changes={changes.status === "fulfilled" ? changes.value : null}
    />
  );
}

function HeaderStatsSkeleton() {
  return (
    <div aria-hidden="true" className="mb-5 grid gap-px overflow-hidden rounded-lg border border-border bg-border sm:grid-cols-3">
      {[0, 1, 2].map((i) => (
        <div key={i} className="bg-surface px-4 py-3">
          <div className="h-3 w-24 animate-pulse rounded bg-subtle" />
          <div className="mt-2.5 h-5 w-32 animate-pulse rounded bg-subtle" />
        </div>
      ))}
    </div>
  );
}

function HeaderStats({
  overview,
  health,
  changes,
}: {
  overview: CompanyListPage | null;
  health: IngestionHealth | null;
  changes: Changes | null;
}) {
  if (!overview && !health) return null;
  return (
    <dl className="mb-5 grid gap-px overflow-hidden rounded-lg border border-border bg-border sm:grid-cols-3">
      <Stat label="Sponsoring companies">
        {overview ? <span className="tabular-nums">{formatNumber(overview.total)}</span> : "—"}
      </Stat>
      <Stat label="Register updated">
        {health?.sources.length ? (
          <ul className="space-y-0.5">
            {health.sources.map((s) => (
              <SourceLine key={s.source} source={s} />
            ))}
          </ul>
        ) : (
          "—"
        )}
      </Stat>
      <Stat label="Register changes, past 7 days">
        {changes ? (
          <span className="tabular-nums">
            <ChangeCount n={changes.counts.added} sign="+" tone="text-positive" />
            <span className="text-sm font-normal text-muted"> added</span>
            <span className="mx-2 text-border">/</span>
            <ChangeCount n={changes.counts.removed} sign="−" tone="text-danger" />
            <span className="text-sm font-normal text-muted"> removed</span>
          </span>
        ) : (
          "—"
        )}
      </Stat>
    </dl>
  );
}

function ChangeCount({ n, sign, tone }: { n: number; sign: string; tone: string }) {
  // Colour and sign only when something changed; a quiet week reads "0 added / 0 removed".
  return n > 0 ? <span className={tone}>{sign + formatNumber(n)}</span> : <span>0</span>;
}

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="bg-surface px-4 py-3">
      <dt className="text-xs font-medium uppercase tracking-wide text-muted">{label}</dt>
      <dd className="mt-1 text-lg font-semibold text-fg">{children}</dd>
    </div>
  );
}

function SourceLine({ source }: { source: SourceHealth }) {
  const ok = source.last_success;
  const when = ok ? formatDate(ok.source_published_at ?? ok.finished_at ?? ok.started_at) : null;
  const failed = source.last_run?.status === "failed";
  return (
    <li className="text-base">
      <span>{when ?? "Not yet loaded"}</span>
      <span className="text-sm font-normal text-muted"> · {countryName(source.country)}</span>
      {failed && (
        <span
          className="ml-2 align-middle text-xs font-medium text-danger"
          title={source.last_run?.error ?? "Last refresh failed"}
        >
          last refresh failed
        </span>
      )}
    </li>
  );
}
