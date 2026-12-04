import type { Metadata } from "next";
import Link from "next/link";

import { countryName } from "@/lib/format";
import { ROUTES, SOURCES, type Country } from "@/lib/routes";

export const metadata: Metadata = {
  title: "About",
  description: "What Landfall shows, where the data comes from, and what each visa route means.",
  alternates: { canonical: "/about" },
};

const COUNTRY_ORDER: Country[] = ["GB", "NL", "DK", "US"];

export default function AboutPage() {
  return (
    <article className="mx-auto max-w-3xl px-4 pb-8 pt-14 sm:px-6 sm:pt-20">
      <p className="text-xs font-medium uppercase tracking-[0.14em] text-accent">About</p>
      <h1 className="mt-3 font-serif text-5xl leading-[1.05] tracking-tight text-fg sm:text-6xl">
        Find who can bring you over.
      </h1>
      <p className="mt-6 text-lg leading-relaxed text-muted">
        Landfall gathers the companies that can sponsor a work visa in the United Kingdom, the Netherlands, Denmark
        and the United States into one place, from official government data. One company, every country it sponsors
        in, and how many people it actually brings over.
      </p>

      <Section title="What a listing means">
        <p>
          A company is listed when a government register says it may sponsor work visas, or when USCIS approved H-1B
          petitions it filed. <strong className="font-medium text-fg">It doesn’t mean the company is hiring</strong>, or
          that it will sponsor every role. Use it to find employers worth applying to.
        </p>
        <p>
          <Link href="/jobs" className="font-medium text-fg underline-offset-4 hover:underline">Jobs</Link> lists open
          roles at sponsoring tech companies, read once a day from the public job boards they publish on Greenhouse,
          Ashby and Lever. Each role links to the company’s own posting, and shows what that posting says about visa
          sponsorship, quoted. Roles marked “Can sponsor” are at companies licensed to sponsor in that country whose
          posting doesn’t say no; most postings don’t mention sponsorship at all, so ask the employer.
        </p>
        <p>
          Registers change. Always confirm a company’s status with the official source before you rely on it.
        </p>
      </Section>

      <Section title="Where the data comes from">
        <ul className="divide-y divide-border overflow-hidden rounded-xl border border-border bg-surface">
          {SOURCES.map((s) => (
            <li key={s.country} className="flex flex-col gap-1 px-5 py-4 sm:flex-row sm:items-baseline sm:justify-between">
              <div>
                <p className="font-medium text-fg">{countryName(s.country)}</p>
                <p className="text-sm text-muted">
                  {s.publisher}: {s.name}
                </p>
              </div>
              <a
                href={s.url}
                target="_blank"
                rel="noreferrer"
                className="shrink-0 text-sm font-medium text-accent underline-offset-4 hover:underline"
              >
                Official source ↗
              </a>
            </li>
          ))}
        </ul>
        <p>
          The UK, Dutch and Danish registers are checked every day. US figures are new-employment H-1B approvals per
          fiscal year (October to September), pulled company by company from the USCIS hub. Approvals are not job
          openings.
        </p>
      </Section>

      <Section title="One company, every country">
        <p>
          Registers list legal entities: “Google UK Limited”, “Google Netherlands B.V.”, “GOOGLE LLC”. Landfall brings
          them together under one company, so you can see at a glance where it sponsors.
        </p>
        <p>
          <strong className="font-medium text-fg">Well-known companies</strong> are the S&amp;P 500 and a curated list
          of tech companies. Their entities are matched automatically when the name is unambiguous, and reviewed by
          hand when it isn’t. Every other employer on a register is listed on its own.
        </p>
      </Section>

      <Section title="Visa routes explained" id="routes">
        <p>Short summaries of the routes and labels the registers use. The official source is always the reference.</p>
        {COUNTRY_ORDER.map((country) => {
          const routes = Object.entries(ROUTES).filter(([, r]) => r.country === country);
          return (
            <div key={country} className="pt-2">
              <h3 className="text-xs font-medium uppercase tracking-[0.12em] text-muted">{countryName(country)}</h3>
              <dl className="mt-3 divide-y divide-border rounded-xl border border-border bg-surface">
                {routes.map(([name, r]) => (
                  <div key={name} className="grid gap-1 px-5 py-3.5 sm:grid-cols-[minmax(0,15rem)_1fr] sm:gap-6">
                    <dt className="text-sm font-medium text-fg">{name}</dt>
                    <dd className="text-sm leading-relaxed text-muted">{r.text}</dd>
                  </div>
                ))}
              </dl>
            </div>
          );
        })}
      </Section>

      <p className="mt-16">
        <Link
          href="/"
          className="inline-flex items-center gap-2 rounded-full bg-accent px-5 py-2.5 text-sm font-medium text-accent-fg transition-opacity hover:opacity-90"
        >
          Search companies <span aria-hidden="true">→</span>
        </Link>
      </p>
    </article>
  );
}

function Section({ title, id, children }: { title: string; id?: string; children: React.ReactNode }) {
  return (
    <section id={id} className="mt-16 scroll-mt-24">
      <h2 className="font-serif text-3xl tracking-tight text-fg">{title}</h2>
      <div className="mt-5 space-y-4 leading-relaxed text-muted">{children}</div>
    </section>
  );
}
