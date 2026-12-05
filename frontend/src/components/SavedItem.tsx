"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { removeSaved, setHidden, updateSaved } from "@/app/actions/me";
import type { SavedJob, SavedStatus } from "@/lib/api";
import { countryShort, formatDate } from "@/lib/format";
import { STATUS_LABEL, STATUSES } from "@/lib/saved";
import { companyHref } from "@/lib/slug";

const STATUS_TONE: Record<SavedStatus, string> = {
  saved: "bg-subtle text-fg-soft",
  applied: "bg-accent-soft text-accent",
  interviewing: "bg-accent-soft text-accent",
  offer: "bg-accent text-accent-fg",
  rejected: "bg-subtle text-muted",
};

/** One saved role in the tracker: change its stage, keep notes, open or remove it. */
export function SavedItem({ item }: { item: SavedJob }) {
  const router = useRouter();
  const [entry, setEntry] = useState(item);
  const [notes, setNotes] = useState(item.notes ?? "");
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const [pending, start] = useTransition();

  function patch(p: { status?: SavedStatus; notes?: string }) {
    setError("");
    start(async () => {
      const r = await updateSaved(entry.id, p);
      if (!r.ok) return setError(r.signin ? "Your session ended. Sign in again." : (r.error ?? "Couldn’t save."));
      setEntry(r.data as SavedJob);
      setEditing(false);
      router.refresh();
    });
  }

  const place = entry.location || entry.countries.map(countryShort).join(", ");
  return (
    <li className={`rounded-xl border border-border bg-surface p-4 sm:p-5 ${entry.open ? "" : "opacity-80"}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-base font-semibold leading-snug">
            {entry.open ? (
              <a href={entry.url} target="_blank" rel="noopener" className="hover:text-accent">
                {entry.title}
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
            ) : (
              entry.title
            )}
          </p>
          <p className="mt-0.5 text-[13px] text-muted">
            {entry.company_id ? (
              <Link href={companyHref(entry.company_id, entry.company_name)} className="font-medium text-fg hover:text-accent">
                {entry.company_name}
              </Link>
            ) : (
              <span className="font-medium text-fg">{entry.company_name}</span>
            )}
            {place && ` · ${place}`}
          </p>
          <p className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-muted">
            <span className={`rounded-full px-2.5 py-0.5 font-semibold ${STATUS_TONE[entry.status]}`}>{STATUS_LABEL[entry.status]}</span>
            {!entry.open && <span className="rounded-full border border-dashed border-border-strong px-2.5 py-0.5 font-medium">Closed: no longer on the board</span>}
            {entry.sponsorship === "offered" && <span className="rounded-full bg-accent-soft px-2.5 py-0.5 font-semibold text-accent">Says it sponsors</span>}
            <span>
              {entry.applied_at ? `Applied ${formatDate(entry.applied_at)}` : `Saved ${formatDate(entry.created_at)}`}
            </span>
          </p>
        </div>
          <select
            aria-label={`Stage for ${entry.title}`}
            value={entry.status}
            disabled={pending}
            onChange={(e) => patch({ status: e.target.value as SavedStatus })}
            className="h-10 rounded-[10px] border border-border-strong bg-surface px-3 text-sm font-semibold text-fg disabled:opacity-60"
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {STATUS_LABEL[s]}
              </option>
            ))}
          </select>
      </div>

      {editing ? (
        <form
          className="mt-3"
          onSubmit={(e) => {
            e.preventDefault();
            patch({ notes });
          }}
        >
          <label htmlFor={`notes-${entry.id}`} className="sr-only">Notes</label>
          <textarea
            id={`notes-${entry.id}`}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            maxLength={2000}
            rows={3}
            autoFocus
            placeholder="Recruiter’s name, interview dates, salary talked about…"
            className="w-full rounded-[10px] border border-border-strong bg-bg px-3 py-2 text-sm"
          />
          <div className="mt-2 flex gap-2">
            <button type="submit" disabled={pending} className="h-9 rounded-[10px] bg-fg px-4 text-[13px] font-semibold text-bg disabled:opacity-60">
              Save notes
            </button>
            <button type="button" onClick={() => { setNotes(entry.notes ?? ""); setEditing(false); }} className="h-9 px-3 text-[13px] font-medium text-muted hover:text-fg">
              Cancel
            </button>
          </div>
        </form>
      ) : entry.notes ? (
        <p className="mt-3 whitespace-pre-line rounded-[10px] bg-subtle px-3 py-2 text-sm text-fg-soft">{entry.notes}</p>
      ) : null}

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] font-medium text-muted">
        {!editing && (
          <button type="button" onClick={() => setEditing(true)} className="hover:text-fg">
            {entry.notes ? "Edit notes" : "Add notes"}
          </button>
        )}
        {entry.open && (
          <a href={entry.url} target="_blank" rel="noopener" className="hover:text-fg">
            Open posting
          </a>
        )}
        <button
          type="button"
          disabled={pending}
          onClick={() =>
            start(async () => {
              const r = await removeSaved(entry.id);
              if (!r.ok) return setError(r.error ?? "Couldn’t remove.");
              router.refresh();
            })
          }
          className="hover:text-danger disabled:opacity-60"
        >
          Remove
        </button>
        {error && <span className="text-danger">{error}</span>}
      </div>
    </li>
  );
}

/** Undo "Not interested". */
export function UnhideButton({ jobId }: { jobId: number }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  return (
    <button
      type="button"
      disabled={pending}
      onClick={() =>
        start(async () => {
          await setHidden(jobId, false);
          router.refresh();
        })
      }
      className="h-9 shrink-0 rounded-[10px] border border-border-strong px-3 text-[13px] font-semibold hover:border-fg/40 disabled:opacity-60"
    >
      Show again
    </button>
  );
}
