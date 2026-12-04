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
