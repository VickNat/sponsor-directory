import type { NextRequest } from "next/server";

import { api, type NewSponsor } from "@/lib/api";
import { countryInText, countryShort } from "@/lib/format";
import { companyHref } from "@/lib/slug";

const COUNTRIES = ["GB", "NL", "DK"];
const MAX_ITEMS = 200;

const esc = (s: string) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/**
 * RSS 2.0 feed of employers newly licensed to sponsor in the last 7 days, well-known companies
 * first. ?country=GB|NL|DK narrows it. One item per company and country, so a feed reader shows
 * each new licence once (the guid stays stable across daily refreshes).
 */
export async function GET(request: NextRequest) {
  const raw = (request.nextUrl.searchParams.get("country") ?? "").toUpperCase();
  const country = COUNTRIES.includes(raw) ? raw : "";
  const origin = request.nextUrl.origin;
  let data;
  try {
    data = await api.newSponsors(7, country, MAX_ITEMS);
  } catch {
    return new Response("Feed temporarily unavailable", { status: 502 });
  }
  const items = [...data.notable, ...data.others]
    .flatMap((s) => s.added.map((e) => item(s, e, origin)))
    .slice(0, MAX_ITEMS);
  const where = country ? ` in ${countryInText(country)}` : "";
  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
<title>${esc(`Landfall: new visa sponsors${where}`)}</title>
<link>${esc(`${origin}/new${country ? `?country=${country}` : ""}`)}</link>
<atom:link href="${esc(request.nextUrl.href)}" rel="self" type="application/rss+xml"/>
<description>${esc(`Employers newly licensed to sponsor work visas${where || " in the UK, the Netherlands and Denmark"}, from the official registers.`)}</description>
<language>en</language>
${items.join("\n")}
</channel>
</rss>
`;
  return new Response(xml, {
    headers: {
      "Content-Type": "application/rss+xml; charset=utf-8",
      "Cache-Control": "public, max-age=0, s-maxage=1800, stale-while-revalidate=86400",
    },
  });
}

function item(s: NewSponsor, e: NewSponsor["added"][number], origin: string): string {
  const link = origin + companyHref(s.id, s.name);
  const verb = e.status === "returning" ? "is back on" : "joined";
  const title = `${s.name} ${verb} the ${countryShort(e.country)} sponsor register`;
  const parts = [
    `${s.name} ${verb} the register of visa sponsors in ${countryInText(e.country)}.`,
    e.routes.length ? `Routes: ${e.routes.join(", ")}.` : "",
    s.careers_url ? `Careers: ${s.careers_url}` : "",
  ].filter(Boolean);
  return `<item>
<title>${esc(title)}</title>
<link>${esc(link)}</link>
<guid isPermaLink="false">landfall-new-${s.id}-${e.country}-${e.added_at.slice(0, 10)}</guid>
<pubDate>${new Date(e.added_at).toUTCString()}</pubDate>
<description>${esc(parts.join(" "))}</description>
</item>`;
}
