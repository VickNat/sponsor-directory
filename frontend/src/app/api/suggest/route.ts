import type { NextRequest } from "next/server";

import { api } from "@/lib/api";

export type Suggestion = {
  id: number;
  name: string;
  countries: string[];
  lists: string[];
};

/**
 * Search-as-you-type for the home page's search box. Proxies the API on the server, so the
 * browser never needs the API's URL (and the API needs no CORS for it). Short answers are cached
 * at the CDN: the same prefixes come up again and again.
 */
export async function GET(request: NextRequest) {
  const q = (request.nextUrl.searchParams.get("q") ?? "").trim().slice(0, 100);
  if (q.length < 2) return Response.json([]);
  try {
    const page = await api.suggest(q);
    const items: Suggestion[] = page.items.map((c) => ({
      id: c.id,
      name: c.name,
      countries: c.countries,
      lists: c.lists,
    }));
    return Response.json(items, {
      headers: { "Cache-Control": "public, max-age=60, s-maxage=300, stale-while-revalidate=600" },
    });
  } catch {
    return Response.json([], { status: 502 });
  }
}
