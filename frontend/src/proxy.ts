import { NextResponse, type NextRequest } from "next/server";

import { COUNTRY_COOKIE, parsePref } from "@/lib/prefs";
import { companySlug } from "@/lib/slug";

const API_URL = (process.env.API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
const SITE_KEY = process.env.API_KEY ? `?_k=${encodeURIComponent(process.env.API_KEY)}` : "";

/**
 * Old company links (/companies/123, before names were in URLs) get a permanent redirect to
 * /companies/123-name, so search engines move their ranking over. This runs only for bare ids;
 * if the lookup fails, the page renders anyway (it accepts bare ids too).
 */
// The company directory lived at "/" until the jobs-first redesign; its filters are these params.
const DIRECTORY_PARAMS = ["q", "all", "country", "route", "tech", "sector", "sp500", "min_us", "sort", "page"];

export async function proxy(request: NextRequest) {
  if (request.nextUrl.pathname === "/") {
    // Old directory links (/?tech=1&country=GB) move to /companies, permanently.
    if (DIRECTORY_PARAMS.some((p) => request.nextUrl.searchParams.has(p))) {
      const url = request.nextUrl.clone();
      url.pathname = "/companies";
      return NextResponse.redirect(url, 308);
    }
    // A visitor who picked a "Working in" country gets that country's prerendered home page.
    const pref = parsePref(request.cookies.get(COUNTRY_COOKIE)?.value);
    if (!pref) return NextResponse.next();
    const url = request.nextUrl.clone();
    url.pathname = `/landing/${pref.toLowerCase()}`;
    return NextResponse.rewrite(url);
  }
  const id = request.nextUrl.pathname.split("/")[2];
  try {
    const res = await fetch(`${API_URL}/companies/${id}${SITE_KEY}`);
    if (!res.ok) return NextResponse.next();
    const { name } = (await res.json()) as { name: string };
    const url = request.nextUrl.clone();
    url.pathname = `/companies/${companySlug(Number(id), name)}`;
    return NextResponse.redirect(url, 308);
  } catch {
    return NextResponse.next();
  }
}

export const config = {
  matcher: ["/", "/companies/:id(\\d{1,10})"],
};
