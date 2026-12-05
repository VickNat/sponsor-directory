import { after, type NextRequest } from "next/server";

import { API_URL } from "@/lib/api";
import { PARTNERS } from "@/lib/partners";

const BOT = /bot|crawl|spider|slurp|preview|fetch|monitor|curl|wget|python|headless/i;

/** A partner link: count the click (after responding, never slowing the visitor down), then send
 * them on. Counts are daily totals per partner, placement and country, nothing about the person. */
export async function GET(request: NextRequest, { params }: { params: Promise<{ partner: string }> }) {
  const { partner: key } = await params;
  const partner = PARTNERS.find((p) => p.key === key);
  if (!partner) return new Response("Not found", { status: 404 });
  const placement = request.nextUrl.searchParams.get("p") ?? "";
  const country = request.nextUrl.searchParams.get("c") ?? "";
  if (!BOT.test(request.headers.get("user-agent") ?? "")) {
    after(() =>
      fetch(`${API_URL}/partners/click`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ partner: partner.key, placement, country }),
        signal: AbortSignal.timeout(3000),
      }).catch(() => undefined),
    );
  }
  return new Response(null, {
    status: 302,
    headers: { Location: partner.url, "Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow" },
  });
}
