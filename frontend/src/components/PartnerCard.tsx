import Link from "next/link";

import { goHref, type Partner, type Placement } from "@/lib/partners";

/** A partner link, always labelled as one. `row` sits in the jobs list; `card` elsewhere. */
export function PartnerCard({ partner: p, placement, country = "", variant = "card" }: {
  partner: Partner; placement: Placement; country?: string; variant?: "card" | "row";
}) {
  const label = (
    <Link href="/partners" className="eyebrow text-muted hover:text-fg" title="Why you see this">
      Partner
    </Link>
  );
  const cta = (
    <a href={goHref(p, placement, country)} target="_blank" rel="sponsored noopener" className="inline-flex items-center gap-1.5 text-sm font-semibold text-accent hover:underline">
      {p.cta}
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" aria-hidden="true"><path d="M7 17 17 7M8 7h9v9" /></svg>
      <span className="sr-only">(partner link, opens in a new tab)</span>
    </a>
  );
  if (variant === "row") {
    return (
      <aside aria-label={`Partner: ${p.name}`} className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-xl border border-dashed border-border-strong px-4 py-3.5">
        <div className="min-w-0 flex-[1_1_260px]">
          {label}
          <p className="mt-1 text-[15px] font-semibold leading-snug">{p.headline}</p>
          <p className="mt-0.5 text-[13px] text-muted">{p.blurb}</p>
        </div>
        {cta}
      </aside>
    );
  }
  return (
    <aside aria-label={`Partner: ${p.name}`} className="rounded-xl border border-border bg-subtle/60 p-4">
      {label}
      <p className="mt-1.5 text-[15px] font-semibold leading-snug">{p.headline}</p>
      <p className="mt-1 text-[13px] leading-relaxed text-muted">{p.blurb}</p>
      <div className="mt-2.5">{cta}</div>
    </aside>
  );
}
