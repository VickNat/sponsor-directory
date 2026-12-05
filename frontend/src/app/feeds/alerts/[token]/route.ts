import type { NextRequest } from "next/server";

import { API_URL, type Job } from "@/lib/api";
import { countryShort } from "@/lib/format";

const esc = (s: string) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/** A job alert's private RSS feed: its newest matching roles. The token in the URL is the only
 * key (no session: feed readers can't sign in), so it isn't indexed or cached publicly. */
export async function GET(request: NextRequest, { params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  const res = await fetch(`${API_URL}/feeds/alerts/${encodeURIComponent(token)}`, { cache: "no-store" }).catch(() => null);
  if (!res || res.status === 404) return new Response("No such feed", { status: 404 });
  if (!res.ok) return new Response("Feed temporarily unavailable", { status: 502 });
  const feed = (await res.json()) as { label: string; items: Job[] };
  const origin = request.nextUrl.origin;
  const items = feed.items.map((j) => {
    const sponsor = j.sponsorship === "offered" ? "The posting says it sponsors visas." : j.licensed_in.length
      ? `${j.company.name} is licensed to sponsor in ${j.licensed_in.map(countryShort).join(", ")}.` : "";
    return `<item>
<title>${esc(`${j.title}, ${j.company.name}`)}</title>
<link>${esc(j.url)}</link>
<guid isPermaLink="false">landfall-job-${j.id}</guid>
<pubDate>${new Date(j.first_seen).toUTCString()}</pubDate>
<description>${esc([j.location || j.countries.map(countryShort).join(", "), sponsor].filter(Boolean).join(". "))}</description>
</item>`;
  });
  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
<title>${esc(`Landfall alert: ${feed.label}`)}</title>
<link>${esc(`${origin}/alerts`)}</link>
<atom:link href="${esc(request.nextUrl.href)}" rel="self" type="application/rss+xml"/>
<description>${esc(`New roles at visa sponsors matching ${feed.label}.`)}</description>
<language>en</language>
${items.join("\n")}
</channel>
</rss>
`;
  return new Response(xml, {
    headers: {
      "Content-Type": "application/rss+xml; charset=utf-8",
      "Cache-Control": "private, max-age=900",
      "X-Robots-Tag": "noindex",
    },
  });
}
