import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { BackLink } from "@/components/BackLink";
import { SignalPill, Verdict } from "@/components/JobBoard";
import { Monogram } from "@/components/Monogram";
import { api, ApiError, type JobDetail } from "@/lib/api";
import { countryShort } from "@/lib/format";
import { formatSalary, postedAgo } from "@/lib/jobs";
import { landingHref } from "@/lib/landing";
import { levelLabel, roleLabel } from "@/lib/roles";
import { SITE_URL } from "@/lib/site";
import { companyHref, jobHref, parseCompanySlug } from "@/lib/slug";

type Props = { params: Promise<{ slug: string }> };

const place = (j: JobDetail) => j.location || j.countries.map(countryShort).join(", ");

function sponsorLine(j: JobDetail): string {
  if (j.sponsorship === "offered") return "The posting says it sponsors visas.";
  if (j.sponsorship === "not_offered") return "The posting says it can’t sponsor.";
  if (j.licensed_in.length) return `${j.company.name} is licensed to sponsor in ${j.licensed_in.map(countryShort).join(", ")}.`;
  return "";
}

async function load(slug: string): Promise<JobDetail | null> {
  const id = parseCompanySlug(slug);
  if (!id) return null;
  try {
    return await api.job(id);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const j = await load((await params).slug).catch(() => null);
  if (!j) return { title: "Role not found", robots: { index: false } };
  const url = jobHref(j.id, j.title, j.company.name);
  const description = [`${j.title} at ${j.company.name}, ${place(j)}.`, sponsorLine(j), "Apply on the employer’s own site."]
    .filter(Boolean).join(" ");
  return {
    title: `${j.title} at ${j.company.name}`,
    description,
    alternates: { canonical: url },
    openGraph: { title: `${j.title} at ${j.company.name}`, description, url, type: "website" },
  };
}

export default function JobPage({ params }: Props) {
  return (
    <div className="mx-auto max-w-[880px] px-4 pb-16 pt-7 sm:px-6">
      <BackLink fallbackHref="/jobs" fallbackLabel="All jobs" />
      <Suspense fallback={<div className="mt-7 h-96 animate-pulse rounded-2xl bg-subtle" aria-hidden="true" />}>
        {params.then(({ slug }) => <Role slug={slug} />)}
      </Suspense>
    </div>
  );
}

async function Role({ slug }: { slug: string }) {
  await connection(); // request-time: a filled role must 404 the day it closes
  const j = await load(slug);
  if (!j) notFound();
  const salary = formatSalary(j.salary);
  const more = j.countries[0] ? landingHref(j.countries[0], j.role_type) : null;
  const facts = [
    { label: "Where", value: place(j) },
    { label: "Role", value: [roleLabel(j.role_type), levelLabel(j.level)].filter(Boolean).join(" · ") || "Not stated" },
    { label: "Team", value: j.department ?? "Not stated" },
    { label: "Posted", value: postedAgo(j.posted_at) || "Not stated" },
    ...(salary ? [{ label: "Salary", value: salary }] : []),
  ];
  return (
    <article className="mt-7">
      <JobJsonLd j={j} />
      <p className="flex items-center gap-2.5 text-sm">
        <Monogram name={j.company.name} size="sm" />
        <Link href={companyHref(j.company.id, j.company.name)} className="font-semibold hover:text-accent">{j.company.name}</Link>
      </p>
      <h1 className="mt-3.5 font-serif text-[2.2rem] font-normal leading-[1.08] tracking-[-0.015em] sm:text-[2.8rem]">{j.title}</h1>
      <p className="mt-2 flex flex-wrap items-center gap-2 text-sm text-muted">
        {place(j)} <SignalPill job={j} />
      </p>

      <div className="mt-6"><Verdict job={j} /></div>

      <dl className="mt-6 grid grid-cols-2 gap-x-4 gap-y-3.5 text-sm sm:grid-cols-3">
        {facts.map((f) => (
          <div key={f.label}>
            <dt className="text-xs text-muted">{f.label}</dt>
            <dd className="mt-0.5 font-medium">{f.value}</dd>
          </div>
        ))}
      </dl>

      <a href={j.url} target="_blank" rel="noopener" className="mt-7 inline-flex h-12 items-center rounded-[10px] bg-accent px-6 font-semibold text-accent-fg hover:opacity-90">
        Apply on {j.company.name}’s site
        <span className="sr-only"> (opens in a new tab)</span>
      </a>

      {j.description && (
        <section aria-labelledby="about-role" className="mt-10 border-t border-border pt-8">
          <h2 id="about-role" className="font-serif text-2xl">About the role</h2>
          <p className="mt-3 whitespace-pre-line leading-relaxed text-fg-soft">{j.description}</p>
          <p className="mt-4 text-sm">
            <a href={j.url} target="_blank" rel="noopener" className="font-semibold text-accent hover:underline">Read the full posting</a>
            <span className="text-muted"> on {j.company.name}’s site.</span>
          </p>
        </section>
      )}

      <p className="mt-10 flex flex-wrap gap-x-5 gap-y-2 border-t border-border pt-6 text-sm">
        <Link href={companyHref(j.company.id, j.company.name)} className="font-semibold text-accent hover:underline">
          Where {j.company.name} can sponsor
        </Link>
        {more && (
          <Link href={more} className="font-semibold text-accent hover:underline">
            More {roleLabel(j.role_type)?.toLowerCase() ?? ""} jobs with visa sponsorship
          </Link>
        )}
      </p>
    </article>
  );
}

const EMPLOYMENT: Record<string, string> = { intern: "INTERN" };

/** schema.org JobPosting, read by Google's job search. Only facts we have; nothing invented. */
function JobJsonLd({ j }: { j: JobDetail }) {
  const remote = j.workplace === "remote";
  const data = {
    "@context": "https://schema.org",
    "@type": "JobPosting",
    title: j.title,
    description: (j.description || [`${j.title} at ${j.company.name}, ${place(j)}.`, sponsorLine(j)].join(" ")).replace(/\n/g, "<br>"),
    datePosted: (j.posted_at ?? j.first_seen).slice(0, 10),
    hiringOrganization: { "@type": "Organization", name: j.company.name, sameAs: SITE_URL + companyHref(j.company.id, j.company.name) },
    ...(remote
      ? { jobLocationType: "TELECOMMUTE", applicantLocationRequirements: j.countries.map((c) => ({ "@type": "Country", name: c })) }
      : {
          jobLocation: (j.countries.length ? j.countries : [""]).map((c) => ({
            "@type": "Place",
            address: { "@type": "PostalAddress", addressLocality: j.location.split(/[;,|]/)[0].trim(), addressCountry: c },
          })),
        }),
    ...(j.level && EMPLOYMENT[j.level] ? { employmentType: EMPLOYMENT[j.level] } : {}),
    ...(j.salary && (j.salary.min || j.salary.max) && j.salary.currency
      ? {
          baseSalary: {
            "@type": "MonetaryAmount",
            currency: j.salary.currency,
            value: {
              "@type": "QuantitativeValue",
              ...(j.salary.min ? { minValue: j.salary.min } : {}),
              ...(j.salary.max ? { maxValue: j.salary.max } : {}),
              unitText: (j.salary.interval ?? "year").toUpperCase(),
            },
          },
        }
      : {}),
    directApply: false,
  };
  const json = JSON.stringify(data).replace(/</g, "\\u003c");
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: json }} />;
}
