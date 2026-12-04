import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { ListMemory } from "@/components/BackLink";
import { Monogram } from "@/components/Monogram";
import { CountryBadges, ListBadges } from "@/components/Badges";
import { ErrorPanel } from "@/components/Results";
import { RouteChip } from "@/components/RouteInfo";
import { api, ApiError, type NewSponsor, type NewSponsors } from "@/lib/api";
import { byCountryOrder, countryInText, countryName, countryShort, formatDate, formatNumber } from "@/lib/format";
import { companyHref } from "@/lib/slug";

export const metadata: Metadata = {
  title: "New sponsors",
  description:
    "Companies newly licensed to sponsor work visas in the UK, the Netherlands and Denmark, updated daily from the official registers.",
  alternates: {
    canonical: "/new",
    types: { "application/rss+xml": [{ url: "/new/feed.xml", title: "Landfall: new sponsors" }] },
  },
};

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

// Registers with daily additions. US H-1B data is yearly, so it has no "new this week".
const REGISTER_COUNTRIES = ["GB", "NL", "DK"];
const PERIODS = [7, 30];

function parse(sp: Record<string, string | string[] | undefined>) {
  const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";
  const days = Number(one(sp.days));
  const country = one(sp.country).toUpperCase();
  return {
    days: PERIODS.includes(days) ? days : 7,
    country: REGISTER_COUNTRIES.includes(country) ? country : "",
  };
}

function href(days: number, country: string) {
  const q = new URLSearchParams();
  if (days !== 7) q.set("days", String(days));
  if (country) q.set("country", country);
  const s = q.toString();
  return s ? `/new?${s}` : "/new";
}

export default function NewSponsorsPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <div className="mx-auto max-w-6xl px-4 sm:px-6">
      <section className="pb-10 pt-14 sm:pt-20">
        <p className="eyebrow text-accent">New sponsors</p>
        <h1 className="mt-3 max-w-3xl font-serif text-[2.6rem] font-normal leading-[1.04] tracking-[-0.02em] text-fg sm:text-6xl">
          Newly able to sponsor.
        </h1>
        <p className="mt-5 max-w-2xl text-lg leading-relaxed text-muted">
          Employers that just joined the UK, Dutch or Danish sponsor registers. Checked daily. A new licence can be a sign a company
          plans to hire from abroad, though it isn’t a job opening.
        </p>
        <Suspense fallback={<div className="mt-8 h-10" aria-hidden="true" />}>
          <Controls searchParams={searchParams} />
        </Suspense>
      </section>
      <Suspense fallback={<NewSkeleton />}>
        <NewList searchParams={searchParams} />
      </Suspense>
      <ListMemory />
    </div>
  );
}

const chip = (on: boolean) =>
  `inline-flex h-10 items-center rounded-full border px-4 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 ${
    on ? "border-fg bg-fg text-bg" : "border-border bg-surface text-fg hover:border-fg/40"
  }`;

async function Controls({ searchParams }: { searchParams: SearchParams }) {
  const { days, country } = parse(await searchParams);
  return (
    <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">
      <nav aria-label="Period" className="flex gap-2">
        {PERIODS.map((d) => (
          <Link key={d} href={href(d, country)} aria-current={d === days ? "page" : undefined} className={chip(d === days)} scroll={false}>
            Last {d} days
          </Link>
        ))}
      </nav>
      <nav aria-label="Country" className="flex flex-wrap gap-2">
        {["", ...REGISTER_COUNTRIES].map((c) => (
          <Link key={c || "all"} href={href(days, c)} aria-current={c === country ? "page" : undefined} className={chip(c === country)} scroll={false}>
            {c ? countryName(c) : "All countries"}
          </Link>
        ))}
      </nav>
      <a href={`/new/feed.xml${country ? `?country=${country}` : ""}`} className="inline-flex items-center gap-1.5 text-sm font-medium text-accent underline-offset-4 hover:underline">
        <RssIcon /> RSS feed
      </a>
    </div>
  );
}

async function NewList({ searchParams }: { searchParams: SearchParams }) {
  const { days, country } = parse(await searchParams);
  let data: NewSponsors;
  try {
    data = await api.newSponsors(days, country);
  } catch (e) {
    return <ErrorPanel title="Couldn’t load new sponsors" message={e instanceof ApiError ? e.message : "Something went wrong."} />;
  }
  const where = country ? ` in ${countryInText(country)}` : "";
  if (data.total === 0) {
    return (
      <p className="rounded-2xl border border-dashed border-border px-6 py-10 text-center text-muted">
        No new sponsors{where} in the last {days} days.
      </p>
    );
  }
  const counts = Object.entries(data.by_country).sort(([a], [b]) => byCountryOrder(a, b));
  return (
    <>
      <p className="text-sm text-muted">
        <span className="font-medium text-fg">{formatNumber(data.total)}</span> employers newly licensed{where} since{" "}
        {formatDate(data.since)}
        {!country && counts.length > 1 && (
          <> ({counts.map(([c, n]) => `${countryShort(c)} ${formatNumber(n)}`).join(" · ")})</>
        )}
        .
      </p>

      <section aria-labelledby="notable-heading" className="mt-10">
        <h2 id="notable-heading" className="font-serif text-3xl tracking-tight text-fg sm:text-4xl">
          Well-known companies
        </h2>
        <p className="mt-2 text-sm text-muted">Tech companies first, then the rest of the S&amp;P 500.</p>
        {data.notable.length ? (
          <ul className="mt-5 grid gap-4 md:grid-cols-2">
            {data.notable.map((s) => (
              <NotableCard key={s.id} s={s} />
            ))}
          </ul>
        ) : (
          <p className="mt-5 rounded-2xl border border-dashed border-border px-6 py-6 text-sm text-muted">
            None this time. Big employers rarely need a new licence; most of the action is smaller companies.
          </p>
        )}
      </section>

      {data.others_total > 0 && (
        <section aria-labelledby="others-heading" className="mt-14">
          <h2 id="others-heading" className="font-serif text-3xl tracking-tight text-fg sm:text-4xl">
            All new employers{" "}
            <span className="font-sans text-lg tabular-nums text-muted">{formatNumber(data.others_total)}</span>
          </h2>
          <ol className="mt-5 divide-y divide-border overflow-hidden rounded-2xl border border-border bg-surface">
            {data.others.map((s) => (
              <OtherRow key={s.id} s={s} />
            ))}
          </ol>
          {data.others_total > data.others.length && (
            <p className="mt-3 text-sm text-muted">
              Showing the latest {formatNumber(data.others.length)} of {formatNumber(data.others_total)}.
              {!country && " Pick a country to narrow it down."}
            </p>
          )}
        </section>
      )}
    </>
  );
}

function Added({ s }: { s: NewSponsor }) {
  return (
    <span>
      {s.added.map((e, i) => (
        <span key={e.country}>
          {i > 0 && ", "}
          {e.status === "returning" ? "Back on" : "New on"} the {countryShort(e.country)} register {formatDate(e.added_at)}
        </span>
      ))}
    </span>
  );
}

function NotableCard({ s }: { s: NewSponsor }) {
  const routes = [...new Set(s.added.flatMap((e) => e.routes))];
  return (
    <li className="group relative flex flex-col rounded-2xl border border-border bg-surface p-6 transition-colors hover:border-fg/30">
      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
        <Monogram name={s.name} />
        <Link
          href={companyHref(s.id, s.name)}
          className="font-serif text-2xl leading-tight text-fg outline-offset-4 after:absolute after:inset-0 after:content-[''] group-hover:text-accent"
        >
          {s.name}
        </Link>
        <ListBadges lists={s.lists} segment={s.segment} />
      </div>
      <p className="mt-1 text-sm text-muted">
        <Added s={s} />
      </p>
      {routes.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-1.5">
          {routes.map((r) => (
            <RouteChip key={r} route={r} />
          ))}
        </div>
      )}
      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
        <CountryBadges countries={s.countries} />
        {s.careers_url && (
          <a
            href={s.careers_url}
            target="_blank"
            rel="noopener noreferrer"
            className="relative z-10 text-sm font-medium text-accent underline-offset-4 hover:underline"
          >
            Careers<span aria-hidden="true"> ↗</span>
            <span className="sr-only"> at {s.name} (opens in a new tab)</span>
          </a>
        )}
      </div>
    </li>
  );
}

function OtherRow({ s }: { s: NewSponsor }) {
  const latest = s.added[0];
  const routes = [...new Set(s.added.flatMap((e) => e.routes))];
  return (
    <li className="group relative grid gap-2 px-5 py-3.5 transition-colors hover:bg-subtle/60 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:gap-6 sm:px-6">
      <div className="min-w-0">
        <Link
          href={companyHref(s.id, s.name)}
          className="break-words font-medium text-fg outline-offset-4 after:absolute after:inset-0 after:content-[''] group-hover:text-accent"
        >
          {s.name}
        </Link>
        {routes.length > 0 && (
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {routes.slice(0, 3).map((r) => (
              <RouteChip key={r} route={r} />
            ))}
            {routes.length > 3 && <span className="px-1 text-xs text-muted">+{routes.length - 3} more</span>}
          </div>
        )}
      </div>
      <p className="flex items-center gap-3 text-xs text-muted sm:justify-end">
        {s.added
          .map((e) => countryShort(e.country) + (e.status === "returning" ? " (back)" : ""))
          .join(", ")}
        <span aria-hidden="true">·</span>
        <span className="tabular-nums">{formatDate(latest.added_at)}</span>
      </p>
    </li>
  );
}

function RssIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
      <path d="M4 11a9 9 0 0 1 9 9" />
      <path d="M4 4a16 16 0 0 1 16 16" />
      <circle cx="5" cy="19" r="1" />
    </svg>
  );
}

function NewSkeleton() {
  return (
    <div aria-hidden="true">
      <div className="h-4 w-80 max-w-full animate-pulse rounded bg-subtle" />
      <div className="mt-10 h-9 w-72 animate-pulse rounded-lg bg-subtle" />
      <div className="mt-5 grid gap-4 md:grid-cols-2">
        {[0, 1].map((i) => (
          <div key={i} className="h-44 animate-pulse rounded-2xl border border-border bg-surface" />
        ))}
      </div>
    </div>
  );
}
