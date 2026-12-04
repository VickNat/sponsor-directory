"use client";

import { useRouter } from "next/navigation";
import { useRef, useSyncExternalStore } from "react";

import { countryName, countryShort } from "@/lib/format";
import { COUNTRY_COOKIE, parsePref, PREF_COUNTRIES, prefCookie } from "@/lib/prefs";

function readCookie(): string {
  const m = document.cookie.match(new RegExp(`(?:^|; )${COUNTRY_COOKIE}=([^;]*)`));
  return parsePref(m?.[1]);
}

const listeners = new Set<() => void>();
const subscribe = (fn: () => void) => {
  listeners.add(fn);
  return () => listeners.delete(fn);
};

function savePref(country: string) {
  document.cookie = prefCookie(country);
  listeners.forEach((fn) => fn());
}

/** "Working in [UK]": where the visitor wants to work. Jobs and the home page follow it. */
export function CountryPicker({ compact = false }: { compact?: boolean }) {
  const country = useSyncExternalStore(subscribe, readCookie, () => "");
  const router = useRouter();
  const ref = useRef<HTMLDetailsElement>(null);

  function choose(next: string) {
    savePref(next);
    if (ref.current) ref.current.open = false;
    // On the jobs list a country in the URL would win over the preference: replace it.
    if (window.location.pathname === "/jobs") {
      const url = new URL(window.location.href);
      url.searchParams.delete("page");
      if (next) url.searchParams.set("country", next);
      else url.searchParams.set("country", "all");
      router.replace(url.pathname + url.search, { scroll: false });
    } else {
      router.refresh();
    }
  }

  return (
    <details ref={ref} className="group relative">
      <summary
        className="flex h-10 cursor-pointer list-none items-center gap-2 rounded-full border border-border-strong bg-surface px-3.5 text-[13px] font-medium text-fg hover:border-fg/40 [&::-webkit-details-marker]:hidden"
        aria-label={`Working in: ${country ? countryName(country) : "anywhere"}. Change`}
      >
        {!compact && <span className="text-muted">Working in</span>}
        <span className="rounded bg-accent-soft px-1.5 py-0.5 font-mono text-xs text-accent">
          {country ? countryShort(country) : "Any"}
        </span>
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" className="transition-transform group-open:rotate-180" aria-hidden="true">
          <path d="m6 9 6 6 6-6" />
        </svg>
      </summary>
      <div className="absolute right-0 z-40 mt-2 w-60 overflow-hidden rounded-xl border border-border bg-surface p-1.5 shadow-[0_16px_40px_-20px_rgba(0,0,0,0.35)]">
        <p className="eyebrow px-2.5 pb-1.5 pt-1 text-muted">Where do you want to work?</p>
        {["", ...PREF_COUNTRIES].map((c) => (
          <button
            key={c || "any"}
            type="button"
            onClick={() => choose(c)}
            aria-pressed={country === c}
            className={`flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-sm hover:bg-subtle ${country === c ? "font-semibold text-fg" : "text-fg-soft"}`}
          >
            {c ? countryName(c) : "Anywhere"}
            <span className="font-mono text-xs text-muted">{c ? countryShort(c) : "All"}</span>
          </button>
        ))}
      </div>
    </details>
  );
}
