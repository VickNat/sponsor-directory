import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { PartnerCard } from "@/components/PartnerCard";
import { PARTNERS, PARTNERS_ENABLED } from "@/lib/partners";

export const metadata: Metadata = {
  title: "Partners",
  description: "The services Landfall recommends for moving abroad for work, and how partner links work.",
  alternates: { canonical: "/partners" },
};

/** Disclosure: what partner links are, why they're there, and every partner we show. */
export default function PartnersPage() {
  if (!PARTNERS_ENABLED) notFound();
  return (
    <article className="mx-auto max-w-[880px] px-4 pb-14 pt-14 sm:px-6 sm:pt-20">
      <p className="eyebrow text-accent">Partners</p>
      <h1 className="mt-3 font-serif text-[2.6rem] font-normal leading-[1.04] tracking-[-0.02em] sm:text-6xl">Help with the move</h1>
      <div className="mt-6 max-w-[640px] space-y-4 leading-relaxed text-fg-soft">
        <p>
          Some links on Landfall are marked <strong className="text-fg">Partner</strong>. They point to services people
          moving for a job tend to need: an English test for a UK visa, a way to move money, health cover, somewhere to live.
        </p>
        <p>
          If you sign up through one, we may earn a commission, at no cost to you. It pays for keeping the data fresh and the
          site free. Partners never affect which jobs or companies we show, or what we say about sponsorship.
          {" "}<Link href="/pricing" className="font-semibold text-accent hover:underline">Pro</Link> members don’t see partner links.
        </p>
        <p>
          We count clicks on partner links as daily totals only; see{" "}
          <Link href="/privacy" className="font-semibold text-accent hover:underline">Privacy</Link>.
        </p>
      </div>
      <h2 className="eyebrow mt-12 text-muted">Our partners</h2>
      <ul className="mt-4 grid gap-3 sm:grid-cols-2">
        {PARTNERS.map((p) => (
          <li key={p.key}>
            <PartnerCard partner={p} placement="partners_page" />
            <p className="mt-1.5 px-1 text-xs text-muted">
              {p.name} · {p.kind}
            </p>
          </li>
        ))}
      </ul>
    </article>
  );
}
