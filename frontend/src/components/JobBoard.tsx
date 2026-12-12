import Link from "next/link";

import { Monogram } from "@/components/Monogram";
import type { Job } from "@/lib/api";
import { countryInText, countryShort } from "@/lib/format";
import { formatSalary, postedAgo } from "@/lib/jobs";
import { levelLabel, roleLabel } from "@/lib/roles";
import { companyHref, jobHref } from "@/lib/slug";

const WORKPLACE: Record<string, string> = { remote: "Remote", hybrid: "Hybrid", onsite: "On-site" };

/** One short label for what we know about sponsorship for a role, in the site's two phrases:
 * "Says it sponsors" (the posting) and "Licensed in UK" (the register). */
export function signal(j: Job): { label: string; tone: "yes" | "no" | "neutral" } | null {
  if (j.sponsorship === "offered") return { label: "Says it sponsors", tone: "yes" };
  if (j.sponsorship === "not_offered") return { label: "Says no sponsorship", tone: "no" };
  if (j.sponsorship === "unclear") return { label: "Mixed sponsorship info", tone: "neutral" };
  if (j.licensed_in.length) return { label: `Licensed in ${j.licensed_in.map(countryShort).join(", ")}`, tone: "neutral" };
  return null;
}

const TONE = {
  yes: "bg-accent-soft text-accent",
  no: "bg-subtle text-muted",
  neutral: "bg-subtle text-fg-soft",
};

export function SignalPill({ job }: { job: Job }) {
  const s = signal(job);
  if (!s) return null;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${TONE[s.tone]}`}>
      <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-current" />
      {s.label}
    </span>
  );
}

const place = (j: Job) => j.location || j.countries.map(countryShort).join(", ");

/** A row in the jobs list (wrap it in an <li>): selecting it shows the role in the preview pane (?job=id). */
export function JobRow({ job: j, href, selected, saved = false, isNew = false }: {
  job: Job; href: string; selected: boolean; saved?: boolean; isNew?: boolean;
}) {
  return (
    <Link
        href={href}
        scroll={false}
        aria-current={selected ? "true" : undefined}
        className={`flex gap-3.5 rounded-xl border p-4 transition-colors ${selected ? "border-accent bg-surface" : "border-border bg-surface/60 hover:border-fg/30 hover:bg-surface"}`}
      >
        <Monogram name={j.company.name} />
        <span className="min-w-0 flex-1">
          <span className="block text-base font-semibold leading-snug tracking-[-0.005em] text-fg">{j.title}</span>
          <span className="mt-0.5 block text-[13px] text-muted">
            <span className="font-medium text-fg">{j.company.name}</span> · {place(j)}
            {j.workplace && j.workplace !== "onsite" && ` · ${WORKPLACE[j.workplace]}`}
          </span>
          <span className="mt-2.5 flex flex-wrap items-center gap-1.5">
            <SignalPill job={j} />
            {j.relocation && <span className="rounded-full border border-border px-2.5 py-0.5 text-xs font-medium text-fg-soft">Relocation</span>}
            {formatSalary(j.salary) && <span className="font-mono text-xs text-fg-soft">{formatSalary(j.salary)}</span>}
          </span>
        </span>
        <span className="flex shrink-0 flex-col items-end gap-2 text-xs text-muted">
          {isNew && <span className="rounded-full bg-accent px-2 py-px text-[11px] font-semibold text-accent-fg">New</span>}
          {postedAgo(j.posted_at)}
          {saved && (
            <span className="text-accent" title="Saved to My jobs">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M6 4h12v17l-6-4-6 4z" /></svg>
              <span className="sr-only">Saved</span>
            </span>
          )}
        </span>
      </Link>
  );
}

/** The verdict box: what the posting says, quoted, and what to do about it. */
export function Verdict({ job: j }: { job: Job }) {
  const licensed = j.licensed_in.length ? j.licensed_in.map(countryInText).join(" and ") : null;
  let title: string;
  let advice: string;
  switch (j.sponsorship) {
    case "offered":
      title = "The posting says it sponsors visas";
      advice = j.relocation ? "It also mentions relocation support." : "Confirm the details with the recruiter when you apply.";
      break;
    case "not_offered":
      title = "The posting says it can’t sponsor";
      advice = "This role needs an existing right to work.";
      break;
    case "unclear":
      title = "The posting gives mixed answers";
      advice = "Ask the recruiter which locations can sponsor.";
      break;
    default:
      title = "The posting doesn’t mention sponsorship";
      advice = licensed
        ? `${j.company.name} is licensed to sponsor in ${licensed}. Ask the recruiter whether this role qualifies.`
        : `We have no sponsor licence on record for ${j.company.name} where this role is.`;
  }
  const yes = j.sponsorship === "offered";
  return (
    <div className={`rounded-xl p-[18px] ${yes ? "bg-accent-soft" : "bg-subtle"}`}>
      <p className={`eyebrow ${yes ? "text-accent" : "text-muted"}`}>Visa sponsorship</p>
      <p className="mt-2 text-[17px] font-semibold text-fg">{title}</p>
      {j.sponsorship_note && <p className="mt-2.5 font-serif text-[17px] italic leading-snug text-fg-soft">“{j.sponsorship_note}”</p>}
      <p className="mt-2.5 text-[13px] text-fg-soft">{advice}</p>
    </div>
  );
}

function ApplyLinks({ job: j, extra }: { job: Job; extra?: React.ReactNode }) {
  return (
    <div className="flex flex-wrap gap-2.5">
      <a
        href={j.url}
        data-apply-job={j.id}
        data-apply-title={j.title}
        data-apply-company={j.company.name}
        target="_blank"
        rel="noopener"
        className={`inline-flex h-12 items-center justify-center gap-2 rounded-[10px] bg-accent px-5 font-semibold text-accent-fg hover:opacity-90 ${extra ? "basis-full" : "flex-1"}`}
      >
        Apply on {j.company.name}’s site
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" aria-hidden="true"><path d="M7 17 17 7M8 7h9v9" /></svg>
        <span className="sr-only">(opens in a new tab)</span>
      </a>
      <Link href={companyHref(j.company.id, j.company.name)} className={`inline-flex h-12 items-center justify-center rounded-[10px] border border-border-strong px-4 font-semibold text-fg hover:border-fg/40 ${extra ? "flex-1" : ""}`}>
        Company
      </Link>
      {extra}
    </div>
  );
}

/** The selected role in full: on wide screens beside the list, on phones under its row. */
/** `save` and `hide` are the signed-in controls (SaveControls), and `partner` a PartnerCard,
 * all passed in by the page. */
export function JobPreview({ job: j, compact = false, save, hide, partner }: {
  job: Job; compact?: boolean; save?: React.ReactNode; hide?: React.ReactNode; partner?: React.ReactNode;
}) {
  const facts = [
    { label: "Licensed to sponsor in", value: j.licensed_in.length ? j.licensed_in.map(countryShort).join(" · ") : "None on record", mono: true },
    { label: "Role", value: [roleLabel(j.role_type), levelLabel(j.level)].filter(Boolean).join(" · ") || "Not stated" },
    { label: "Team", value: j.department ?? "Not stated" },
    { label: "Work", value: j.workplace ? WORKPLACE[j.workplace] : "Not stated" },
    { label: "Posted", value: postedAgo(j.posted_at) || "Not stated" },
    ...(formatSalary(j.salary) ? [{ label: "Salary", value: formatSalary(j.salary)!, mono: true }] : []),
  ];
  return (
    <article aria-label={`${j.title} at ${j.company.name}`} className={`flex flex-col gap-5 ${compact ? "" : "rounded-2xl border border-border bg-surface p-7"}`}>
      {!compact && (
        <div>
          <p className="flex items-center gap-2.5 text-sm">
            <Monogram name={j.company.name} size="sm" />
            <Link href={companyHref(j.company.id, j.company.name)} className="font-semibold hover:text-accent">
              {j.company.name}
            </Link>
          </p>
          <h2 className="mt-3.5 font-serif text-[1.9rem] font-normal leading-[1.1] tracking-[-0.015em]">{j.title}</h2>
          <p className="mt-2 text-sm text-muted">{place(j)}</p>
        </div>
      )}
      <Verdict job={j} />
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3.5 text-sm">
        {facts.map((f) => (
          <div key={f.label}>
            <dt className="text-xs text-muted">{f.label}</dt>
            <dd className={`mt-0.5 font-medium ${f.mono ? "font-mono" : ""}`}>{f.value}</dd>
          </div>
        ))}
      </dl>
      <ApplyLinks job={j} extra={save} />
      <p className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
        <span>
          From {j.company.name}’s own job board, checked daily.{" "}
          <Link href={jobHref(j.id, j.title, j.company.name)} className="font-semibold text-accent hover:underline">Full details</Link>
        </span>
        {hide}
      </p>
      {partner}
    </article>
  );
}
