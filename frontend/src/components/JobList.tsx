import Link from "next/link";

import type { Job } from "@/lib/api";
import { countryShort, segmentShort } from "@/lib/format";
import { formatSalary, postedAgo } from "@/lib/jobs";
import { companyHref } from "@/lib/slug";

const WORKPLACE: Record<string, string> = { remote: "Remote", hybrid: "Hybrid", onsite: "On-site" };

/** Open roles as a list. Each links out to the posting on the company's own board. */
export function JobList({ jobs, showCompany = true }: { jobs: Job[]; showCompany?: boolean }) {
  return (
    <ol className="divide-y divide-border overflow-hidden rounded-2xl border border-border bg-surface">
      {jobs.map((j) => (
        <JobRow key={j.id} job={j} showCompany={showCompany} />
      ))}
    </ol>
  );
}

function JobRow({ job: j, showCompany }: { job: Job; showCompany: boolean }) {
  const salary = formatSalary(j.salary);
  const facts = [
    j.location || j.countries.map(countryShort).join(", "),
    j.workplace ? WORKPLACE[j.workplace] : null,
    salary,
    postedAgo(j.posted_at),
  ].filter(Boolean);
  return (
    <li className="grid gap-3 px-5 py-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-start sm:gap-6 sm:px-6">
      <div className="min-w-0">
        {showCompany && (
          <p className="flex flex-wrap items-center gap-x-2 text-sm">
            <Link href={companyHref(j.company.id, j.company.name)} className="font-medium text-fg underline-offset-4 hover:underline">
              {j.company.name}
            </Link>
            {segmentShort(j.company.segment) && (
              <span className="rounded-full bg-accent/10 px-2 text-[11px] font-medium leading-5 text-accent">
                {segmentShort(j.company.segment)}
              </span>
            )}
          </p>
        )}
        <h3 className="mt-0.5 break-words text-[1.05rem] font-medium leading-snug text-fg">
          <a href={j.url} target="_blank" rel="noopener" className="outline-offset-4 hover:text-accent">
            {j.title}
            <span className="sr-only"> at {j.company.name} (opens the company’s job page in a new tab)</span>
          </a>
        </h3>
        <p className="mt-1 text-sm text-muted">
          {j.department && <span>{j.department} · </span>}
          {facts.join(" · ")}
        </p>
        <SponsorshipLine job={j} />
      </div>
      <a
        href={j.url}
        target="_blank"
        rel="noopener"
        aria-hidden="true"
        tabIndex={-1}
        className="inline-flex h-9 shrink-0 items-center justify-self-start rounded-full border border-border px-4 text-sm font-medium text-fg hover:border-fg/40 sm:justify-self-end"
      >
        View &amp; apply ↗
      </a>
    </li>
  );
}

/** What the posting says about visas (quoted), else whether the company is licensed there. */
function SponsorshipLine({ job: j }: { job: Job }) {
  const pill = "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium";
  const licensed = j.licensed_in.map(countryShort).join(", ");
  const badges = [];
  if (j.sponsorship === "offered") {
    badges.push(<span key="s" className={`${pill} bg-positive/10 text-positive`}>Posting says it sponsors visas</span>);
  } else if (j.sponsorship === "not_offered") {
    badges.push(<span key="s" className={`${pill} bg-subtle text-muted`}>Posting says no sponsorship</span>);
  } else if (j.sponsorship === "unclear") {
    badges.push(<span key="s" className={`${pill} bg-subtle text-fg`}>Mixed sponsorship info</span>);
  }
  if (licensed && j.sponsorship !== "not_offered") {
    badges.push(<span key="l" className={`${pill} border border-border text-fg`}>Licensed to sponsor in {licensed}</span>);
  }
  if (j.relocation) {
    badges.push(<span key="r" className={`${pill} border border-border text-fg`}>Relocation support</span>);
  }
  if (!badges.length && !j.sponsorship_note) return null;
  return (
    <div className="mt-2.5">
      {badges.length > 0 && <div className="flex flex-wrap gap-1.5">{badges}</div>}
      {j.sponsorship_note && (
        <p className="mt-1.5 max-w-2xl text-xs italic leading-relaxed text-muted">“{j.sponsorship_note}”</p>
      )}
    </div>
  );
}
