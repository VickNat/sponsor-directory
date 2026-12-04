import { NextResponse, type NextRequest } from "next/server";

import { companySlug } from "@/lib/slug";

const API_URL = (process.env.API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

/**
 * Old company links (/companies/123, before names were in URLs) get a permanent redirect to
 * /companies/123-name, so search engines move their ranking over. This runs only for bare ids;
 * if the lookup fails, the page renders anyway (it accepts bare ids too).
 */
export async function proxy(request: NextRequest) {
  const id = request.nextUrl.pathname.split("/")[2];
  try {
    const res = await fetch(`${API_URL}/companies/${id}`);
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
  matcher: "/companies/:id(\\d{1,10})",
};
