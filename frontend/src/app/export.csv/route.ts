import type { NextRequest } from "next/server";

import { fetchCompaniesCsv } from "@/lib/api";
import { parseFilters } from "@/lib/format";

/**
 * The directory's current results as a CSV download: same query string as the home page
 * (/?tech=1&country=GB → /export.csv?tech=1&country=GB), up to FREE_CSV_ROWS rows (Pro: more, P6).
 * Proxied so the browser never needs the API's URL.
 */
export async function GET(request: NextRequest) {
  const sp: Record<string, string> = Object.fromEntries(request.nextUrl.searchParams);
  const filters = parseFilters(sp);
  let res: Response;
  try {
    res = await fetchCompaniesCsv(filters);
  } catch {
    return new Response("The directory is unavailable right now. Try again in a minute.", { status: 502 });
  }
  if (!res.ok) return new Response(`The API returned ${res.status}.`, { status: 502 });
  const day = new Date().toISOString().slice(0, 10);
  return new Response(res.body, {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="landfall-companies-${day}.csv"`,
      "X-Total-Count": res.headers.get("X-Total-Count") ?? "",
      "X-Truncated": res.headers.get("X-Truncated") ?? "false",
      "Cache-Control": "public, max-age=0, s-maxage=300, stale-while-revalidate=86400",
    },
  });
}
