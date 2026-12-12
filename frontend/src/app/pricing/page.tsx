import type { Metadata } from "next";
import { headers } from "next/headers";
import Link from "next/link";
import { Suspense } from "react";

import { BuyButton } from "@/components/BuyButton";
import { WaitlistButton } from "@/components/WaitlistButton";
import { authConfigured } from "@/lib/auth-config";
import { countryName, formatNumber } from "@/lib/format";
import { currentPlan, FREE, PRO } from "@/lib/plan";
import { PASSES, tierFor } from "@/lib/pricing";

export const metadata: Metadata = {
  title: "Pricing",
  description: "Landfall is free for finding jobs at visa sponsors. Pro adds more alerts, daily emails and bigger exports, priced for where you live.",
  alternates: { canonical: "/pricing" },
};

const ROWS: { label: string; free: string; pro: string }[] = [
  { label: "Jobs and sponsors in the UK, Netherlands, Denmark and US", free: "Everything", pro: "Everything" },
  { label: "Save roles and track applications", free: "Unlimited", pro: "Unlimited" },
  { label: "Job alerts", free: `${FREE.alerts}, weekly email`, pro: `${PRO.alerts}, daily email` },
  { label: "Companies you watch", free: String(FREE.watched), pro: String(PRO.watched) },
  { label: "Partner links", free: "Shown", pro: "None" },
  { label: "CSV download", free: `${formatNumber(FREE.csv_rows)} rows`, pro: `${formatNumber(PRO.csv_rows)} rows` },
  { label: "API requests per key", free: `${formatNumber(FREE.api_per_day)} a day`, pro: `${formatNumber(PRO.api_per_day)} a day` },
];

// Pro can be bought once Dodo is set up (backend DODO_* settings); until then, the waitlist.
const BILLING = process.env.NEXT_PUBLIC_BILLING === "1";

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

export default function PricingPage({ searchParams }: Props) {
  return (
    <article className="mx-auto max-w-[980px] px-4 pb-16 pt-14 sm:px-6 sm:pt-20">
      <p className="eyebrow text-accent">Pricing</p>
      <h1 className="mt-3 max-w-[760px] font-serif text-[2.6rem] font-normal leading-[1.04] tracking-[-0.02em] sm:text-6xl">
        Free to search. Pro for the final stretch.
      </h1>
      <p className="mt-5 max-w-[620px] text-lg text-muted">
        Every job and sponsor is free to see. Pro is a pass for when you’re applying hard: more alerts, daily emails, no partner links.
      </p>
      <Suspense fallback={<div className="mt-10 h-96 animate-pulse rounded-2xl bg-subtle" aria-hidden="true" />}>
        <Plans searchParams={searchParams} />
      </Suspense>

      <section aria-labelledby="compare-h" className="mt-16">
        <h2 id="compare-h" className="font-serif text-[1.9rem] font-normal tracking-[-0.015em]">Free and Pro, side by side</h2>
        <div className="mt-5 overflow-x-auto rounded-2xl border border-border bg-surface">
          <table className="w-full min-w-[560px] border-collapse text-left text-sm">
            <thead>
              <tr className="eyebrow text-muted">
                <th scope="col" className="border-b border-border px-5 py-3.5 font-normal"><span className="sr-only">Feature</span></th>
                <th scope="col" className="border-b border-border px-5 py-3.5 font-normal">Free</th>
                <th scope="col" className="border-b border-border px-5 py-3.5 font-normal text-accent">Pro</th>
              </tr>
            </thead>
            <tbody>
              {ROWS.map((r) => (
                <tr key={r.label} className="border-b border-border last:border-0">
                  <th scope="row" className="px-5 py-3.5 font-medium">{r.label}</th>
                  <td className="px-5 py-3.5 text-fg-soft">{r.free}</td>
                  <td className="px-5 py-3.5 font-semibold">{r.pro}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="faq-h" className="mt-16 max-w-[720px]">
        <h2 id="faq-h" className="font-serif text-[1.9rem] font-normal tracking-[-0.015em]">Questions</h2>
        <dl className="mt-5 space-y-6">
          {[
            ["Does it renew automatically?", "No. A pass is one payment. When it ends you’re back on Free, and everything you saved stays."],
            ["Why do prices depend on where I am?", "So Pro costs about the same share of a salary everywhere. We use the country you’re browsing from, not the one you want to work in."],
            ["Does Pro mean a company will sponsor me?", "No. Nobody can promise that. Pro helps you find and follow the right roles faster; the employer decides on sponsorship."],
            ["Will Free stay free?", "Yes. Searching every job and sponsor, saving roles and tracking applications stay free."],
            ["Can I get a refund?", "Yes. Ask within 14 days of buying a pass for a full refund, for any reason. Payments and refunds are handled by our reseller Dodo Payments."],
          ].map(([q, a]) => (
            <div key={q}>
              <dt className="font-semibold">{q}</dt>
              <dd className="mt-1.5 leading-relaxed text-fg-soft">{a}</dd>
            </div>
          ))}
        </dl>
      </section>
    </article>
  );
}

async function Plans({ searchParams }: Props) {
  const justPaid = (await searchParams).checkout === "done";
  const country = (await headers()).get("x-vercel-ip-country") ?? "";
  const tier = tierFor(country);
  const plan = authConfigured ? await currentPlan() : null;
  const pro = plan?.plan === "pro";
  return (
    <>
    {justPaid && (
      <p role="status" className="mt-10 rounded-2xl border border-accent/40 bg-accent-soft px-5 py-4 text-[15px]">
        <strong className="text-accent">Thank you!</strong>{" "}
        {pro ? "Your Pro pass is active." : "Your payment went through. Pro switches on within a minute; refresh this page if it hasn’t yet."}
      </p>
    )}
    <div className="mt-10 grid gap-4 md:grid-cols-[1fr_1.4fr]">
      <section aria-labelledby="free-h" className="flex flex-col rounded-2xl border border-border bg-surface p-7">
        <h2 id="free-h" className="eyebrow text-muted">Free</h2>
        <p className="mt-3 font-serif text-5xl">$0</p>
        <p className="mt-2 text-sm text-muted">For as long as you like.</p>
        <ul className="mt-6 flex-1 space-y-2.5 text-sm">
          {["Every job and sponsor", "Save and track unlimited roles", `${FREE.alerts} job alerts`, `Watch ${FREE.watched} companies`].map((x) => (
            <li key={x} className="flex gap-2"><Tick />{x}</li>
          ))}
        </ul>
        <Link href={plan ? "/jobs" : "/signin"} className="mt-7 inline-flex h-12 items-center justify-center rounded-[10px] border border-border-strong px-5 font-semibold hover:border-fg/40">
          {plan ? (pro ? "Search jobs" : "Your current plan") : "Create a free account"}
        </Link>
      </section>

      <section aria-labelledby="pro-h" className="flex flex-col rounded-2xl border-2 border-accent bg-surface p-7">
        <div className="flex items-baseline justify-between gap-3">
          <h2 id="pro-h" className="eyebrow text-accent">Pro pass</h2>
          {!BILLING && <span className="rounded-full bg-accent-soft px-2.5 py-0.5 text-xs font-semibold text-accent">Coming soon</span>}
        </div>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {PASSES.map((p) => (
            <div key={p.key} className="rounded-xl border border-border p-4">
              <p className="text-sm font-semibold">{p.label}</p>
              <p className="mt-1 font-serif text-4xl">${p.price[tier]}</p>
              <p className="mt-1 text-xs text-muted">{p.note ?? "One payment, no renewal"}</p>
              {BILLING && authConfigured && (
                <BuyButton pass={p.key} signedIn={Boolean(plan)} label={pro ? `Add ${p.label}` : `Buy ${p.label}`} />
              )}
            </div>
          ))}
        </div>
        <p className="mt-3 text-xs text-muted">
          {country ? `Prices for ${countryName(country)}. ` : ""}Charged in your local currency. No automatic renewal.
          {" "}Full refund within 14 days (<Link href="/refunds" className="underline underline-offset-2 hover:text-fg">Refund Policy</Link>).
        </p>
        <ul className="mt-5 flex-1 space-y-2.5 text-sm">
          {["Everything in Free", `${PRO.alerts} job alerts with daily emails`, `Watch ${PRO.watched} companies`, "No partner links",
            `CSV downloads up to ${formatNumber(PRO.csv_rows)} rows`, `API: ${formatNumber(PRO.api_per_day)} requests a day`].map((x) => (
            <li key={x} className="flex gap-2"><Tick />{x}</li>
          ))}
        </ul>
        <div className="mt-7">
          {pro ? (
            <p className="rounded-[10px] bg-accent-soft px-4 py-3 text-center text-sm font-semibold text-accent">
              You have Pro{plan?.period_end ? ` until ${new Date(plan.period_end).toLocaleDateString("en-GB", { day: "numeric", month: "long" })}` : ""}.
            </p>
          ) : BILLING ? (
            <p className="text-center text-xs text-muted">Secure checkout by Dodo Payments. Full refund within 14 days.</p>
          ) : authConfigured ? (
            <WaitlistButton onList={plan?.on_waitlist ?? false} signedIn={Boolean(plan)} country={country} />
          ) : (
            <p className="text-center text-sm text-muted">Pro launches soon.</p>
          )}
        </div>
      </section>
    </div>
    </>
  );
}

function Tick() {
  return (
    <svg className="mt-0.5 shrink-0 text-accent" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" aria-hidden="true">
      <path d="m5 12 5 5 9-10" />
    </svg>
  );
}
