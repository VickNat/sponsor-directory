import { byCountryOrder, countryName, countryShort, LIST_LABELS } from "@/lib/format";

/** "Sponsors in" badges: one neutral pill per country, labelled (never colour alone). */
export function CountryBadges({ countries: given, size = "sm" }: { countries: string[]; size?: "sm" | "md" }) {
  if (!given.length) return <span className="text-xs text-muted">None current</span>;
  // Same order as the filter buttons (UK, NL, DK, US), not alphabetical by ISO code.
  const countries = [...given].sort(byCountryOrder);
  const pill =
    size === "md"
      ? "rounded-md border border-border bg-subtle px-2 py-0.5 text-sm font-medium text-fg"
      : "rounded border border-border bg-subtle px-1.5 py-0.5 text-xs font-medium text-fg";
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

/** Curated-list badges ("S&P 500", "Tech"), quieter than country badges. */
export function ListBadges({ lists }: { lists: string[] }) {
  const known = lists.filter((l) => LIST_LABELS[l]);
  if (!known.length) return null;
  return (
    <ul className="inline-flex flex-wrap gap-1 align-middle">
      {known.map((l) => (
        <li
          key={l}
          className="rounded-full border border-accent/30 px-1.5 text-[11px] font-medium leading-4 text-accent"
        >
          {LIST_LABELS[l]}
        </li>
      ))}
    </ul>
  );
}
