import { cookies } from "next/headers";

import { COUNTRY_COOKIE, FOR_YOU_COOKIE, type ForYou, parseForYou, parsePref } from "./prefs";
import { VISIT_COOKIE, visitSince } from "./visit";

/** The visitor's "Working in" country ("" = anywhere). Reading it makes the caller request-time. */
export async function preferredCountry(): Promise<string> {
  return parsePref((await cookies()).get(COUNTRY_COOKIE)?.value);
}

/** Roles first seen after this (ms) are "new since your last visit"; null on a first visit. */
export async function lastVisitSince(): Promise<number | null> {
  return visitSince((await cookies()).get(VISIT_COOKIE)?.value, Date.now());
}

/** The visitor's "For you" choices (role type, level), or empty. */
export async function forYouPref(): Promise<ForYou> {
  return parseForYou(decodeURIComponent((await cookies()).get(FOR_YOU_COOKIE)?.value ?? ""));
}
