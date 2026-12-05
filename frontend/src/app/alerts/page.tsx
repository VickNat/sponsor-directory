import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { AlertSettings, MarkAllSeen, SeenLink } from "@/components/AlertControls";
import { Monogram } from "@/components/Monogram";
import type { Inbox, Job } from "@/lib/api";
import { authConfigured } from "@/lib/auth-config";
import { countryShort, formatDate, formatNumber } from "@/lib/format";
import { alertHref, jobsHref, postedAgo } from "@/lib/jobs";
import { SITE_URL } from "@/lib/site";
import { currentPlan, FREE, PRO } from "@/lib/plan";
import { getViewer, userApi } from "@/lib/viewer";

export const metadata: Metadata = { title: "Alerts", robots: { index: false } };

// Email digests are built (backend `cli alerts digest`) but switched off until the site has its
// own domain to send from.
const EMAIL_ENABLED = process.env.NEXT_PUBLIC_EMAIL_ENABLED === "1";

export default function AlertsPage() {
  return (
    <div className="mx-auto max-w-[880px] px-4 pb-16 pt-12 sm:px-6 sm:pt-16">
      <Suspense fallback={<div className="h-72 animate-pulse rounded-2xl bg-subtle" aria-hidden="true" />}>
        <Alerts />
      </Suspense>
    </div>
  );
}

async function Alerts() {
  if (!authConfigured) redirect("/signin");
  const viewer = await getViewer();
  if (!viewer) redirect("/signin?next=/alerts");
  const [inbox, plan] = await Promise.all([userApi<Inbox>(viewer, "GET", "/me/inbox"), currentPlan()]);
  const maxAlerts = plan?.limits.alerts ?? FREE.alerts;

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-serif text-[2.4rem] font-normal leading-tight tracking-[-0.02em] sm:text-[3rem]">Alerts</h1>
          <p className="mt-2 text-[15px] text-muted">
            {inbox.new
              ? `${formatNumber(inbox.new)} new ${inbox.new === 1 ? "role" : "roles"} for you since you last looked.`
              : "Nothing new since you last looked. We check every job board daily."}
          </p>
        </div>
        {inbox.new > 0 && <MarkAllSeen />}
      </div>

      {inbox.companies.length > 0 && (
        <section aria-labelledby="watched-h" className="mt-10">
          <h2 id="watched-h" className="eyebrow text-muted">Companies you watch</h2>
          <ul className="mt-3 flex flex-col gap-3">
            {inbox.companies.map((g) => {
              const href = jobsHref({ company: g.company.id, sponsorship: "any", country: "", since: g.seen_at });
              return (
                <li key={g.company.id} className="rounded-xl border border-border bg-surface p-4 sm:p-5">
                  <div className="flex items-center gap-3">
                    <Monogram name={g.company.name} size="sm" />
                    <p className="flex-1 font-semibold">{g.company.name}</p>
                    <NewCount n={g.new} />
                  </div>
                  <Items items={g.items} />
                  <SeenLink href={href} what={{ company_id: g.company.id }} className="mt-3 inline-block text-sm font-semibold text-accent hover:underline">
                    See {g.new === 1 ? "the new role" : `all ${formatNumber(g.new)} new roles`} →
                  </SeenLink>
                </li>
              );
            })}
          </ul>
        </section>
      )}

      <section aria-labelledby="alerts-h" className="mt-10">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="alerts-h" className="eyebrow text-muted">
            Your job alerts · {inbox.alerts.length} of {maxAlerts}
            {plan?.plan !== "pro" && inbox.alerts.length >= maxAlerts && (
              <Link href="/pricing" className="ml-2 normal-case tracking-normal text-accent hover:underline">Pro has {PRO.alerts}</Link>
            )}
          </h2>
          {!EMAIL_ENABLED && inbox.alerts.length > 0 && <p className="text-xs text-muted">Email digests are coming soon. New roles show up here and in each alert’s RSS feed.</p>}
        </div>
        {inbox.alerts.length ? (
          <ul className="mt-3 flex flex-col gap-3">
            {inbox.alerts.map(({ alert: a, new: n, items }) => (
              <li key={a.id} className="rounded-xl border border-border bg-surface p-4 sm:p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <Link href={alertHref(a)} className="font-semibold hover:text-accent">{a.label}</Link>
                    <p className="mt-0.5 text-xs text-muted">Since {formatDate(a.created_at)}</p>
                  </div>
                  <NewCount n={n} />
                </div>
                <Items items={items} />
                <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
                  {n > 0 ? (
                    <SeenLink href={alertHref(a, a.seen_at)} what={{ alert_id: a.id }} className="text-sm font-semibold text-accent hover:underline">
                      See {n === 1 ? "the new role" : `all ${formatNumber(n)} new roles`} →
                    </SeenLink>
                  ) : (
                    <Link href={alertHref(a)} className="text-sm font-semibold text-accent hover:underline">See every match →</Link>
                  )}
                  <AlertSettings alert={a} emailEnabled={EMAIL_ENABLED} feedUrl={`${SITE_URL}/feeds/alerts/${a.token}`} dailyAllowed={Boolean(plan?.limits.daily_email)} />
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <div className="mt-3 rounded-2xl border border-dashed border-border-strong px-6 py-10 text-center">
            <p className="font-semibold">No alerts yet</p>
            <p className="mx-auto mt-1.5 max-w-sm text-sm text-muted">
              Search the jobs, then press <strong className="text-fg">Get alerts for this search</strong>. New roles that match show up here.
            </p>
            <Link href="/jobs" className="mt-4 inline-flex h-10 items-center rounded-full bg-fg px-5 text-sm font-semibold text-bg hover:opacity-90">
              Search jobs
            </Link>
          </div>
        )}
      </section>

      <p className="mt-10 text-[13px] text-muted">
        Follow companies with <strong className="text-fg">Watch</strong> on their pages; manage them in{" "}
        <Link href="/saved?tab=watching" className="font-semibold text-accent hover:underline">My jobs</Link>.
      </p>
    </>
  );
}

function NewCount({ n }: { n: number }) {
  return n > 0 ? (
    <span className="shrink-0 rounded-full bg-accent px-2.5 py-0.5 text-xs font-semibold text-accent-fg">{formatNumber(n)} new</span>
  ) : (
    <span className="shrink-0 text-xs text-muted">Nothing new</span>
  );
}

function Items({ items }: { items: Job[] }) {
  if (!items.length) return null;
  return (
    <ul className="mt-3 divide-y divide-border border-t border-border">
      {items.map((j) => (
        <li key={j.id} className="flex items-baseline justify-between gap-3 py-2.5 text-sm">
          <span className="min-w-0">
            <a href={j.url} target="_blank" rel="noopener" className="font-medium hover:text-accent">
              {j.title}
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
            <span className="text-muted"> · {j.company.name} · {j.location || j.countries.map(countryShort).join(", ")}</span>
          </span>
          <span className="shrink-0 text-xs text-muted">{postedAgo(j.posted_at)}</span>
        </li>
      ))}
    </ul>
  );
}
