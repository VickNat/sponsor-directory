import Link from "next/link";

import { countryName } from "@/lib/format";
import { ROUTES, routeInfo } from "@/lib/routes";

const routeId = (route: string) => "route-" + route.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");

/**
 * One explainer per visa route, rendered once per page as native popovers (top layer, light
 * dismiss, Esc to close; no JavaScript). RouteChip buttons open them by id. Shown as a card at
 * the bottom of the screen, which works the same with a mouse and a thumb.
 */
export function RouteGlossary() {
  return (
    <>
      {Object.entries(ROUTES).map(([name, r]) => (
        <div
          key={name}
          id={routeId(name)}
          popover="auto"
          className="inset-auto bottom-4 left-4 right-4 m-0 mx-auto w-auto max-w-md rounded-2xl border border-border bg-surface p-5 text-fg shadow-[0_16px_40px_-12px_rgba(0,0,0,0.35)] backdrop:bg-black/10"
        >
          <p className="text-xs font-medium uppercase tracking-[0.12em] text-muted">{countryName(r.country)}</p>
          <p className="mt-1.5 font-serif text-2xl leading-tight">{name}</p>
          <p className="mt-2 text-sm leading-relaxed text-muted">{r.text}</p>
          <div className="mt-4 flex items-center justify-between gap-4 text-sm">
            <Link href="/about#routes" className="font-medium text-accent underline-offset-4 hover:underline">
              All routes explained →
            </Link>
            <button
              type="button"
              popoverTarget={routeId(name)}
              popoverTargetAction="hide"
              className="rounded-full px-3 py-1 text-muted hover:bg-subtle hover:text-fg"
            >
              Close
            </button>
          </div>
        </div>
      ))}
    </>
  );
}

/** Chip text: the UK's "Global Business Mobility: " prefix is dropped (the explainer keeps it). */
export const routeLabel = (route: string) => route.replace(/^Global Business Mobility: /, "");

/** A visa route label. Tapping it explains the route, when there is an explainer for it. */
export function RouteChip({ route, size = "sm" }: { route: string; size?: "sm" | "md" }) {
  const base =
    size === "md"
      ? "rounded-lg border border-border bg-subtle px-2.5 py-1 text-sm text-fg"
      : "rounded-md border border-border bg-subtle px-2 py-0.5 text-xs text-fg";
  if (!routeInfo(route)) return <span className={base}>{routeLabel(route)}</span>;
  return (
    <button
      type="button"
      popoverTarget={routeId(route)}
      title="What does this mean?"
      className={`${base} relative z-10 inline-flex items-center gap-1 text-left transition-colors hover:border-accent/40 hover:text-accent`}
    >
      {routeLabel(route)}
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" className="shrink-0 opacity-50" aria-hidden="true">
        <circle cx="12" cy="12" r="9.5" />
        <path d="M12 16.5v-5M12 8h.01" />
      </svg>
    </button>
  );
}
