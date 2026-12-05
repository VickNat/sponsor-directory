import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { Monogram } from "@/components/Monogram";
import { PartnerCard } from "@/components/PartnerCard";
import { SavedItem, UnhideButton } from "@/components/SavedItem";
import { WatchCompanyButton } from "@/components/SaveControls";
import type { HiddenJob, SavedJob, SavedStatus, WatchedCompany } from "@/lib/api";
import { authConfigured } from "@/lib/auth-config";
import { countryShort, formatNumber, segmentShort } from "@/lib/format";
import { jobsHref } from "@/lib/jobs";
import { partnersFor, partnersOn } from "@/lib/partners";
import { STATUS_LABEL, STATUSES } from "@/lib/saved";
import { companyHref } from "@/lib/slug";
import { getViewer, userApi } from "@/lib/viewer";

export const metadata: Metadata = { title: "My jobs", robots: { index: false } };

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };
type Tab = "tracker" | "watching" | "hidden";

const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";

export default function SavedPage({ searchParams }: Props) {
  return (
    <div className="mx-auto max-w-[880px] px-4 pb-16 pt-12 sm:px-6 sm:pt-16">
      <h1 className="font-serif text-[2.4rem] font-normal leading-tight tracking-[-0.02em] sm:text-[3rem]">My jobs</h1>
      <p className="mt-2 text-[15px] text-muted">Roles you saved and where you are with each, plus the companies you follow.</p>
      <Suspense fallback={<div className="mt-8 h-64 animate-pulse rounded-2xl bg-subtle" aria-hidden="true" />}>
        <Mine searchParams={searchParams} />
      </Suspense>
    </div>
  );
}

async function Mine({ searchParams }: Props) {
  if (!authConfigured) redirect("/signin");
  const viewer = await getViewer();
  if (!viewer) redirect("/signin?next=/saved");
  const sp = await searchParams;
  const tab: Tab = one(sp.tab) === "watching" ? "watching" : one(sp.tab) === "hidden" ? "hidden" : "tracker";

  const [saved, watching, hidden] = await Promise.all([
    userApi<SavedJob[]>(viewer, "GET", "/me/saved"),
    userApi<WatchedCompany[]>(viewer, "GET", "/me/watching"),
    userApi<HiddenJob[]>(viewer, "GET", "/me/hidden"),
  ]);

  const tabs: { key: Tab; label: string; n: number }[] = [
    { key: "tracker", label: "Saved roles", n: saved.length },
    { key: "watching", label: "Watching", n: watching.length },
    { key: "hidden", label: "Not interested", n: hidden.length },
  ];
  return (
    <>
      <nav aria-label="My jobs sections" className="mt-8 flex gap-1 border-b border-border">
        {tabs.map((t) => (
          <Link
            key={t.key}
            href={t.key === "tracker" ? "/saved" : `/saved?tab=${t.key}`}
            aria-current={tab === t.key ? "page" : undefined}
            className={`-mb-px border-b-2 px-3 pb-2.5 text-sm font-semibold ${tab === t.key ? "border-accent text-fg" : "border-transparent text-muted hover:text-fg"}`}
          >
            {t.label} <span className="font-mono text-xs font-normal text-muted">{t.n}</span>
          </Link>
        ))}
      </nav>
      <div className="mt-6">
        {tab === "tracker" && <Tracker saved={saved} stage={one(sp.stage)} partners={await partnersOn()} />}
        {tab === "watching" && <Watching companies={watching} />}
        {tab === "hidden" && <Hidden jobs={hidden} />}
      </div>
    </>
  );
}

function Empty({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-2xl border border-dashed border-border-strong px-6 py-10 text-center">
      <p className="font-semibold">{title}</p>
      <p className="mx-auto mt-1.5 max-w-sm text-sm text-muted">{children}</p>
    </div>
  );
}

function Tracker({ saved, stage, partners }: { saved: SavedJob[]; stage: string; partners: boolean }) {
  if (!saved.length) {
    return (
      <Empty title="Nothing saved yet">
        Press <strong className="text-fg">Save</strong> on any role and it lands here, so you can track it from applied to offer.{" "}
        <Link href="/jobs" className="font-semibold text-accent hover:underline">Browse jobs</Link>
      </Empty>
    );
  }
  const count = (s: SavedStatus) => saved.filter((x) => x.status === s).length;
  const active = (STATUSES as string[]).includes(stage) ? (stage as SavedStatus) : null;
  const shown = active ? saved.filter((x) => x.status === active) : saved;
  // Open roles first; within each, the API's order (most recently touched first).
  const ordered = [...shown.filter((x) => x.open), ...shown.filter((x) => !x.open)];
  const chip = (on: boolean) =>
    `inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-[13px] font-semibold ${on ? "border-fg bg-fg text-bg" : "border-border-strong text-fg-soft hover:border-fg/40"}`;
  return (
    <>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by stage">
        <Link href="/saved" className={chip(!active)} aria-current={!active ? "true" : undefined}>
          All <span className="font-mono text-xs opacity-70">{saved.length}</span>
        </Link>
        {STATUSES.filter((s) => count(s) > 0).map((s) => (
          <Link key={s} href={`/saved?stage=${s}`} className={chip(active === s)} aria-current={active === s ? "true" : undefined}>
            {STATUS_LABEL[s]} <span className="font-mono text-xs opacity-70">{count(s)}</span>
          </Link>
        ))}
      </div>
      {partners && <OfferHelp offers={saved.filter((x) => x.status === "offer")} />}
      <ul className="mt-5 flex flex-col gap-3">
        {ordered.map((s) => (
          <SavedItem key={`${s.id}-${s.updated_at}`} item={s} />
        ))}
      </ul>
    </>
  );
}

/** With an offer in hand, the move is next: the partners for those countries. */
function OfferHelp({ offers }: { offers: SavedJob[] }) {
  if (!offers.length) return null;
  const countries = [...new Set(offers.flatMap((o) => o.countries))];
  return (
    <section aria-labelledby="offer-h" className="mt-5 rounded-2xl border border-accent/40 bg-accent-soft/60 p-5">
      <h2 id="offer-h" className="font-serif text-[1.5rem] font-normal leading-tight">Got an offer? Plan the move.</h2>
      <p className="mt-1 text-sm text-fg-soft">Things most people sort out between the offer and their first day.</p>
      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        {partnersFor(countries).slice(0, 3).map((p) => (
          <PartnerCard key={p.key} partner={p} placement="offer" country={countries[0]} />
        ))}
      </div>
    </section>
  );
}

function Watching({ companies }: { companies: WatchedCompany[] }) {
  if (!companies.length) {
    return (
      <Empty title="You’re not watching any companies">
        Press <strong className="text-fg">Watch</strong> on a company page to keep it here with its open roles.{" "}
        <Link href="/companies" className="font-semibold text-accent hover:underline">Browse companies</Link>
      </Empty>
    );
  }
  return (
    <ul className="flex flex-col gap-3">
      {companies.map((c) => (
        <li key={c.id} className="flex flex-wrap items-center gap-4 rounded-xl border border-border bg-surface p-4">
          <Monogram name={c.name} />
          <div className="min-w-0 flex-1">
            <Link href={companyHref(c.id, c.name)} className="font-semibold hover:text-accent">{c.name}</Link>
            <p className="mt-0.5 text-[13px] text-muted">
              {[segmentShort(c.segment), c.countries.length ? `Licensed in ${c.countries.map(countryShort).join(", ")}` : null]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
          {c.open_roles > 0 ? (
            <Link href={jobsHref({ company: c.id, sponsorship: "any", country: "" })} className="text-sm font-semibold text-accent hover:underline">
              {formatNumber(c.open_roles)} open {c.open_roles === 1 ? "role" : "roles"}
            </Link>
          ) : (
            <span className="text-sm text-muted">No open roles</span>
          )}
          <WatchCompanyButton companyId={c.id} watching signedIn />
        </li>
      ))}
    </ul>
  );
}

function Hidden({ jobs }: { jobs: HiddenJob[] }) {
  if (!jobs.length) {
    return (
      <Empty title="No hidden roles">
        Roles you mark <strong className="text-fg">Not interested</strong> disappear from your job lists and show up here, in case you change your mind.
      </Empty>
    );
  }
  return (
    <ul className="divide-y divide-border rounded-xl border border-border bg-surface">
      {jobs.map((j) => (
        <li key={j.job_id} className="flex items-center gap-4 px-4 py-3">
          <div className="min-w-0 flex-1">
            <p className="truncate font-medium">{j.title}</p>
            <p className="text-[13px] text-muted">{j.company_name}</p>
          </div>
          <UnhideButton jobId={j.job_id} />
        </li>
      ))}
    </ul>
  );
}
