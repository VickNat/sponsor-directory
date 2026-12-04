import type { Segment } from "@/lib/api";
import { byCountryOrder, countryName, countryShort, LIST_LABELS, segmentShort } from "@/lib/format";

/** "Sponsors in" badges: one quiet pill per country, labelled (never colour alone). */
export function CountryBadges({ countries: given, size = "sm" }: { countries: string[]; size?: "sm" | "md" }) {
  if (!given.length) return <span className="text-xs text-muted">Not sponsoring now</span>;
  // Same order as the filters (UK, NL, DK, US), not alphabetical by ISO code.
  const countries = [...given].sort(byCountryOrder);
  const pill =
    size === "md"
      ? "rounded-md border border-fg/70 px-2 py-0.5 font-mono text-[13px] font-medium text-fg"
      : "rounded-[5px] border border-border-strong px-1.5 py-px font-mono text-[11px] font-medium text-fg";
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label="Sponsors in">
      {countries.map((c) => (
        <li key={c} title={countryName(c)} className={pill}>
          {countryShort(c)}
          <span className="sr-only"> ({countryName(c)})</span>
        </li>
      ))}
    </ul>
  );
}

/** Quiet badges for what kind of company it is: its tech segment ("Fintech") and "S&P 500". */
export function ListBadges({ lists, segment }: { lists: string[]; segment?: Segment | null }) {
  const labels = [
    segmentShort(segment) ?? (lists.includes("tech") ? LIST_LABELS.tech : null),
    lists.includes("sp500") ? LIST_LABELS.sp500 : null,
  ].filter((l): l is string => Boolean(l));
  if (!labels.length) return null;
  return (
    <ul className="inline-flex flex-wrap gap-1 align-middle">
      {labels.map((l) => (
        <li key={l} className="rounded-full bg-accent-soft px-2 text-[11px] font-semibold leading-5 text-accent">
          {l}
        </li>
      ))}
    </ul>
  );
}
