"use client";

import { useEffect, useState } from "react";

const KEYS: [string, string][] = [
  ["j / k", "Next / previous role"],
  ["s", "Save the role"],
  ["a", "Apply (opens the posting)"],
  ["x", "Not interested"],
  ["/", "Search"],
  ["?", "Show or hide these shortcuts"],
];

const visible = (el: Element | null): el is HTMLElement => !!el && (el as HTMLElement).offsetParent !== null;
const first = (selector: string) => [...document.querySelectorAll(selector)].find(visible) ?? null;

/** Keyboard shortcuts on /jobs, for going through many roles quickly. Desktop only. */
export function JobsKeys() {
  const [help, setHelp] = useState(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.metaKey || e.ctrlKey || e.altKey || t.closest("input, textarea, select, [contenteditable]")) return;
      const rows = [...document.querySelectorAll<HTMLAnchorElement>('section[aria-label="Results"] ol > li > a[href*="job="]')];
      const at = rows.findIndex((a) => a.getAttribute("aria-current") === "true");
      if (e.key === "j" || e.key === "k") {
        const next = rows[Math.max(0, Math.min(rows.length - 1, at + (e.key === "j" ? 1 : -1)))];
        if (next) {
          next.click();
          next.scrollIntoView({ block: "nearest" });
        }
      } else if (e.key === "s") {
        (first('button[title="Save to My jobs"], button[title="Remove from My jobs"]') as HTMLButtonElement | null)?.click();
      } else if (e.key === "a") {
        (first("a[data-apply-job]") as HTMLAnchorElement | null)?.click();
      } else if (e.key === "x") {
        (first("button[data-hide-job]") as HTMLButtonElement | null)?.click();
      } else if (e.key === "/") {
        const q = document.querySelector<HTMLInputElement>('form[role="search"] input[name="q"]');
        if (q) {
          e.preventDefault();
          q.focus();
        }
      } else if (e.key === "?") {
        setHelp((h) => !h);
      } else if (e.key === "Escape") {
        setHelp(false);
      } else return;
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return (
    <>
      <span className="hidden lg:inline">
        <button type="button" onClick={() => setHelp((h) => !h)} className="text-[13px] text-muted hover:text-fg">
          Shortcuts <kbd className="rounded border border-border-strong px-1 font-mono text-[11px]">?</kbd>
        </button>
        {" · "}
      </span>
      {help && (
        <div role="dialog" aria-label="Keyboard shortcuts" className="fixed bottom-6 left-6 z-50 w-72 rounded-2xl border border-border bg-surface p-4 shadow-[0_20px_50px_-20px_rgba(0,0,0,0.45)]">
          <p className="eyebrow text-muted">Keyboard shortcuts</p>
          <dl className="mt-3 space-y-2 text-sm">
            {KEYS.map(([k, v]) => (
              <div key={k} className="flex justify-between gap-3">
                <dt><kbd className="rounded border border-border-strong px-1.5 font-mono text-xs">{k}</kbd></dt>
                <dd className="text-muted">{v}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </>
  );
}
