import { ROLE_TYPES } from "@/lib/roles";

/** Landing pages for searches like "software engineering jobs with visa sponsorship in the UK":
 * /visa-sponsorship-jobs/uk and /visa-sponsorship-jobs/uk/software-engineering. */
export const LANDING_COUNTRIES = [
  { code: "GB", slug: "uk", name: "the UK", short: "UK" },
  { code: "NL", slug: "netherlands", name: "the Netherlands", short: "Netherlands" },
  { code: "DK", slug: "denmark", name: "Denmark", short: "Denmark" },
  { code: "US", slug: "usa", name: "the US", short: "US" },
] as const;

export const landingCountry = (slug: string) => LANDING_COUNTRIES.find((c) => c.slug === slug) ?? null;
export const landingCountryByCode = (code: string) => LANDING_COUNTRIES.find((c) => c.code === code) ?? null;
export const landingRole = (slug: string) => ROLE_TYPES.find((r) => r.slug === slug) ?? null;

export function landingHref(countryCode: string, roleKey?: string | null): string | null {
  const c = landingCountryByCode(countryCode);
  if (!c) return null;
  const r = ROLE_TYPES.find((x) => x.key === roleKey);
  return `/visa-sponsorship-jobs/${c.slug}${r ? `/${r.slug}` : ""}`;
}
