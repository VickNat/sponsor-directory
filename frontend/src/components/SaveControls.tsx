"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { createAlert, removeSaved, saveJob, setHidden, setWatching } from "@/app/actions/me";
import type { AlertFilters, SavedJob } from "@/lib/api";
import { STATUS_LABEL } from "@/lib/saved";

const btn =
  "inline-flex h-12 items-center justify-center gap-2 rounded-[10px] border px-4 font-semibold transition-colors disabled:opacity-60";

function useSignIn() {
  const router = useRouter();
  return () => {
    const here = window.location.pathname + window.location.search;
    router.push(`/signin?next=${encodeURIComponent(here)}`);
  };
}

function Bookmark({ filled }: { filled: boolean }) {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill={filled ? "currentColor" : "none"} stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true">
      <path d="M6 4h12v17l-6-4-6 4z" />
    </svg>
  );
}

/** Save a role (and see where you are with it), or sign in to save. */
export function SaveJobButton({ jobId, saved, signedIn }: { jobId: number; saved: SavedJob | null; signedIn: boolean }) {
  const router = useRouter();
  const signIn = useSignIn();
  const [entry, setEntry] = useState(saved);
  const [error, setError] = useState("");
  const [pending, start] = useTransition();

  function toggle() {
    if (!signedIn) return signIn();
    setError("");
    start(async () => {
      const r = entry ? await removeSaved(entry.id) : await saveJob(jobId);
      if (!r.ok) return r.signin ? signIn() : setError(r.error ?? "Couldn’t save. Try again.");
      setEntry(entry ? null : (r.data as SavedJob));
      router.refresh();
    });
  }

  const label = entry ? (entry.status === "saved" ? "Saved" : STATUS_LABEL[entry.status]) : "Save";
  return (
    <span className="inline-flex flex-1 flex-col">
      <button
        type="button"
        onClick={toggle}
        disabled={pending}
        aria-pressed={Boolean(entry)}
        title={entry ? "Remove from My jobs" : "Save to My jobs"}
        className={`${btn} ${entry ? "border-accent bg-accent-soft text-accent" : "border-border-strong bg-surface text-fg hover:border-fg/40"}`}
      >
        <Bookmark filled={Boolean(entry)} />
        {label}
      </button>
      {error && <span className="mt-1 text-xs text-danger">{error}</span>}
    </span>
  );
}

/** "Not interested": hides the role from your lists (undo from My jobs). */
export function HideJobButton({ jobId, signedIn }: { jobId: number; signedIn: boolean }) {
  const router = useRouter();
  const signIn = useSignIn();
  const [pending, start] = useTransition();
  return (
    <button
      data-hide-job
      type="button"
      disabled={pending}
      onClick={() => {
        if (!signedIn) return signIn();
        start(async () => {
          const r = await setHidden(jobId, true);
          if (!r.ok && r.signin) return signIn();
          const url = new URL(window.location.href);
          url.searchParams.delete("job");
          router.replace(url.pathname + url.search, { scroll: false });
          router.refresh();
        });
      }}
      className="text-[13px] font-medium text-muted underline-offset-4 hover:text-fg hover:underline disabled:opacity-60"
    >
      Not interested
    </button>
  );
}

/** Follow a company: its new roles show up under Alerts. */
export function WatchCompanyButton({ companyId, watching, signedIn }: { companyId: number; watching: boolean; signedIn: boolean }) {
  const router = useRouter();
  const signIn = useSignIn();
  const [on, setOn] = useState(watching);
  const [error, setError] = useState("");
  const [pending, start] = useTransition();
  return (
    <span className="inline-flex flex-col">
    <button
      type="button"
      aria-pressed={on}
      disabled={pending}
      onClick={() => {
        if (!signedIn) return signIn();
        start(async () => {
          setError("");
          const r = await setWatching(companyId, !on);
          if (!r.ok) return r.signin ? signIn() : setError(r.error ?? "Couldn’t update.");
          setOn(!on);
          router.refresh();
        });
      }}
      className={`inline-flex h-[46px] items-center gap-2 rounded-[10px] border px-4 font-semibold transition-colors disabled:opacity-60 ${on ? "border-accent bg-accent-soft text-accent" : "border-border-strong bg-surface text-fg hover:border-fg/40"}`}
    >
      <svg width="16" height="16" viewBox="0 0 24 24" fill={on ? "currentColor" : "none"} stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0" />
      </svg>
      {on ? "Watching" : "Watch"}
    </button>
    {error && (
      <span className="mt-1 max-w-[220px] text-xs text-danger">
        {error}{" "}
        {error.includes("Pro") && <Link href="/pricing" className="font-semibold underline">See Pro</Link>}
      </span>
    )}
    </span>
  );
}

/** "Get alerts" for the current /jobs search: new matches show up under Alerts (and by email,
 * once email is on). The same search twice is one alert. */
export function AlertButton({ filters, alertOn, signedIn }: { filters: AlertFilters; alertOn: boolean; signedIn: boolean }) {
  const signIn = useSignIn();
  const [on, setOn] = useState(alertOn);
  const [error, setError] = useState("");
  const [pending, start] = useTransition();
  if (on) {
    return (
      <span className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-accent">
        <Bell filled />
        Alert on
        <Link href="/alerts" className="font-medium text-muted hover:text-fg hover:underline">Manage</Link>
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-2">
      <button
        type="button"
        disabled={pending}
        onClick={() => {
          if (!signedIn) return signIn();
          setError("");
          start(async () => {
            const r = await createAlert(filters);
            if (!r.ok) return r.signin ? signIn() : setError(r.error ?? "Couldn’t create the alert.");
            setOn(true);
          });
        }}
        className="inline-flex h-8 items-center gap-1.5 rounded-full border border-border-strong bg-surface px-3 text-[13px] font-semibold text-fg hover:border-fg/40 disabled:opacity-60"
      >
        <Bell filled={false} />
        Get alerts for this search
      </button>
      {error && (
        <span className="text-xs text-danger">
          {error}
          {error.includes("Pro") && (
            <>
              {" "}
              <Link href="/pricing" className="font-semibold underline">See Pro</Link>
            </>
          )}
        </span>
      )}
    </span>
  );
}

function Bell({ filled }: { filled: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill={filled ? "currentColor" : "none"} stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0" />
    </svg>
  );
}
