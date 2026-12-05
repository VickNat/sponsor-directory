"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { type ForYou, forYouCookie } from "@/lib/prefs";
import { LEVELS, levelLabel, ROLE_TYPES, roleLabel } from "@/lib/roles";

function remember(v: ForYou) {
  document.cookie = forYouCookie(v);
}

/** "For you": two questions (kind of role, level) that become /jobs' default filters, kept in a
 * cookie so it works without an account. Shown open on a first visit; a chip afterwards. */
export function ForYouCard({ initial }: { initial: ForYou }) {
  const router = useRouter();
  const chosen = Boolean(initial.role || initial.level);
  const [open, setOpen] = useState(!chosen && !initial.skip);
  const [role, setRole] = useState(initial.role);
  const [level, setLevel] = useState(initial.level);

  // Drop explicit role/level from the URL so the saved choice applies.
  function apply(v: ForYou) {
    remember(v);
    setOpen(false);
    const url = new URL(window.location.href);
    for (const k of ["role", "level", "page", "job"]) url.searchParams.delete(k);
    router.push(url.pathname + url.search, { scroll: false });
    router.refresh();
  }

  function showEverything() {
    const url = new URL(window.location.href);
    url.searchParams.set("role", "all");
    url.searchParams.set("level", "all");
    url.searchParams.delete("page");
    router.push(url.pathname + url.search, { scroll: false });
  }

  if (!open) {
    if (!chosen) {
      return (
        <button type="button" onClick={() => setOpen(true)} className="text-[13px] font-semibold text-accent hover:underline">
          Tailor jobs to you
        </button>
      );
    }
    return (
      <span className="inline-flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px]">
        <span className="rounded-full bg-accent-soft px-3 py-1 font-semibold text-accent">
          For you: {[roleLabel(initial.role), levelLabel(initial.level)].filter(Boolean).join(" · ")}
        </span>
        <button type="button" onClick={() => setOpen(true)} className="font-medium text-muted hover:text-fg">Edit</button>
        <button type="button" onClick={showEverything} className="font-medium text-muted hover:text-fg">Show everything</button>
      </span>
    );
  }

  const select = "h-10 rounded-[10px] border border-border-strong bg-surface px-3 text-sm font-medium text-fg";
  return (
    <form
      className="w-full rounded-2xl border border-accent/40 bg-accent-soft/50 p-4 sm:p-5"
      onSubmit={(e) => {
        e.preventDefault();
        apply({ role, level, skip: false });
      }}
    >
      <p className="font-semibold">Tailor jobs to you</p>
      <p className="mt-0.5 text-sm text-muted">Two quick questions. We’ll show matching roles first; you can change this any time.</p>
      <div className="mt-3 flex flex-wrap items-end gap-2.5">
        <label className="flex flex-col gap-1 text-xs text-muted">
          What kind of role?
          <select value={role} onChange={(e) => setRole(e.target.value)} className={select}>
            <option value="">Any role</option>
            {ROLE_TYPES.map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs text-muted">
          What level?
          <select value={level} onChange={(e) => setLevel(e.target.value)} className={select}>
            <option value="">Any level</option>
            {LEVELS.map((l) => <option key={l.key} value={l.key}>{l.label}</option>)}
          </select>
        </label>
        <button type="submit" className="h-10 rounded-[10px] bg-accent px-5 text-sm font-semibold text-accent-fg hover:opacity-90">Show my jobs</button>
        <button
          type="button"
          onClick={() => (chosen ? setOpen(false) : apply({ role: "", level: "", skip: true }))}
          className="h-10 px-2 text-sm font-medium text-muted hover:text-fg"
        >
          {chosen ? "Cancel" : "Not now"}
        </button>
      </div>
    </form>
  );
}
