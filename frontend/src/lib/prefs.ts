/** "Working in": the country a visitor wants to work in, kept in a cookie so server-rendered pages
 * (jobs, home) can default to it. Not personal data: one of four country codes, or nothing. */
export const COUNTRY_COOKIE = "landfall_country";
export const PREF_COUNTRIES = ["GB", "NL", "DK", "US"] as const;
const ONE_YEAR = 60 * 60 * 24 * 365;

export function parsePref(value: string | null | undefined): string {
  const c = (value ?? "").toUpperCase();
  return (PREF_COUNTRIES as readonly string[]).includes(c) ? c : "";
}

export function prefCookie(country: string): string {
  return country
    ? `${COUNTRY_COOKIE}=${country}; Path=/; Max-Age=${ONE_YEAR}; SameSite=Lax`
    : `${COUNTRY_COOKIE}=; Path=/; Max-Age=0; SameSite=Lax`;
}

/** "For you": the role type and level a visitor wants, from the card on /jobs. Not personal data:
 * two short codes. "skip" remembers that they dismissed the card. */
export const FOR_YOU_COOKIE = "landfall_for_you";
export type ForYou = { role: string; level: string; skip: boolean };
export const NO_FOR_YOU: ForYou = { role: "", level: "", skip: false };

export function parseForYou(value: string | null | undefined): ForYou {
  const p = new URLSearchParams(value ?? "");
  return { role: p.get("role") ?? "", level: p.get("level") ?? "", skip: p.get("skip") === "1" };
}

export function forYouCookie(v: ForYou): string {
  const p = new URLSearchParams();
  if (v.role) p.set("role", v.role);
  if (v.level) p.set("level", v.level);
  if (v.skip) p.set("skip", "1");
  return `${FOR_YOU_COOKIE}=${encodeURIComponent(p.toString())}; Path=/; Max-Age=${ONE_YEAR}; SameSite=Lax`;
}
