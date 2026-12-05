import { api } from "@/lib/api";
import { SITE_URL } from "@/lib/site";
import { jobHref } from "@/lib/slug";

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

/** Every open role's page, for search engines (a separate sitemap: roles change daily). */
export async function GET() {
  const jobs = await api.sitemapJobs().catch(() => []);
  const urls = jobs.map(
    (j) => `<url><loc>${esc(SITE_URL + jobHref(j.id, j.title, j.company))}</loc><lastmod>${j.last_seen.slice(0, 10)}</lastmod></url>`,
  );
  const xml = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.join("\n")}\n</urlset>\n`;
  return new Response(xml, {
    headers: { "Content-Type": "application/xml; charset=utf-8", "Cache-Control": "public, max-age=0, s-maxage=3600, stale-while-revalidate=86400" },
  });
}
