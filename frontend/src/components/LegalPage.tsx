import Link from "next/link";

import { CONTACT_EMAIL, LEGAL_UPDATED } from "@/lib/legal";

export type LegalSection = { title: string; body: React.ReactNode };

/** The layout shared by Terms, Refund Policy and Privacy. */
export function LegalPage({ eyebrow, title, intro, sections }: {
  eyebrow: string; title: string; intro: React.ReactNode; sections: LegalSection[];
}) {
  return (
    <article className="mx-auto max-w-[720px] px-4 pb-14 pt-14 sm:px-6 sm:pt-20">
      <p className="eyebrow text-accent">{eyebrow}</p>
      <h1 className="mt-3 font-serif text-[2.6rem] font-normal leading-[1.04] tracking-[-0.02em] sm:text-6xl">{title}</h1>
      <div className="mt-5 text-lg leading-relaxed text-muted">{intro}</div>
      <p className="mt-3 text-sm text-muted">Last updated {LEGAL_UPDATED}.</p>
      <div className="mt-10 space-y-8">
        {sections.map((s, i) => (
          <section key={s.title} aria-labelledby={`legal-${i}`}>
            <h2 id={`legal-${i}`} className="font-serif text-2xl">{s.title}</h2>
            <div className="mt-2 space-y-3 leading-relaxed text-fg-soft [&_a]:font-semibold [&_a]:text-accent [&_a:hover]:underline">{s.body}</div>
          </section>
        ))}
      </div>
      <p className="mt-12 border-t border-border pt-6 text-sm text-muted">
        Questions? Email <a href={`mailto:${CONTACT_EMAIL}`} className="font-semibold text-accent hover:underline">{CONTACT_EMAIL}</a>.
        {" "}See also our <Link href="/terms" className="underline underline-offset-2 hover:text-fg">Terms</Link>,{" "}
        <Link href="/refunds" className="underline underline-offset-2 hover:text-fg">Refund Policy</Link> and{" "}
        <Link href="/privacy" className="underline underline-offset-2 hover:text-fg">Privacy</Link>.
      </p>
    </article>
  );
}
