import { cookies } from "next/headers";

import { COUNTRY_COOKIE, parsePref } from "./prefs";

/** The visitor's "Working in" country ("" = anywhere). Reading it makes the caller request-time. */
export async function preferredCountry(): Promise<string> {
  return parsePref((await cookies()).get(COUNTRY_COOKIE)?.value);
}
