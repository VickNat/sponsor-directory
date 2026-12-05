"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { visitCookie, VISIT_COOKIE } from "@/lib/visit";

const LAST_SEARCH = "landfall_last_search";
const FILTER_KEYS = ["q", "country", "tech", "sponsor", "remote", "relocation", "role", "level"];
const SPONSOR: Record<string, string> = { offered: "Says it sponsors", any: "All roles" };
const COUNTRY: Record<string, string> = { GB: "UK", NL: "Netherlands", DK: "Denmark", US: "US", ALL: "Anywhere" };

function saveVisit() {
  const raw = document.cookie.split("; ").find((c) => c.startsWith(`${VISIT_COOKIE}=`))?.split("=")[1];
  document.cookie = visitCookie(raw, Date.now());
}

function label(qs: string): string {
  const p = new URLSearchParams(qs);
  return [
    p.get("q") && `“${p.get("q")}”`,
    p.get("country") && COUNTRY[p.get("country")!.toUpperCase()],
    p.get("remote") && "Remote",
    p.get("relocation") && "Relocation",
    SPONSOR[p.get("sponsor") ?? ""],
  ].filter(Boolean).join(" · ") || "Your filters";
}

/** The jobs page's memory: records this visit (for "New" badges next time) and the last search;
 * on a plain /jobs, offers to pick that search up again. Renders nothing until it has something. */
export function JobsMemory() {
  const [last, setLast] = useState<string | null>(null);
  useEffect(() => {
    saveVisit();
    try {
      const p = new URLSearchParams(location.search);
      const kept = new URLSearchParams();
      for (const k of FILTER_KEYS) if (p.get(k)) kept.set(k, p.get(k)!);
      const qs = kept.toString();
      if (p.get("company") || p.get("since")) return; // a company's roles or an alert link: not a search
      // Searching: remember it (a bare country is just the "Working in" preference, not worth it).
      if (qs && [...kept.keys()].some((k) => k !== "country")) localStorage.setItem(LAST_SEARCH, qs);
      else if (!location.search) {
        // eslint-disable-next-line react-hooks/set-state-in-effect -- storage exists only after hydration
        setLast(localStorage.getItem(LAST_SEARCH));
      }
    } catch {
      /* storage blocked */
    }
  }, []);
  if (!last) return null;
  return (
    <Link href={`/jobs?${last}`} className="inline-flex max-w-full items-center gap-2 rounded-full border border-border-strong bg-surface px-3.5 py-1.5 text-[13px] hover:border-fg/40">
      <span className="text-muted">Your last search:</span>
      <span className="truncate font-semibold">{label(last)}</span>
      <span aria-hidden="true">→</span>
    </Link>
  );
}
