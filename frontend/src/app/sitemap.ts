import type { MetadataRoute } from "next";
import { connection } from "next/server";

import { api } from "@/lib/api";
import { LANDING_COUNTRIES, landingHref } from "@/lib/landing";
import { ROLE_TYPES } from "@/lib/roles";
import { SITE_URL } from "@/lib/site";
import { companyHref } from "@/lib/slug";

/**
 * The site's pages plus every company worth indexing (well-known ones and multi-country
 * sponsors; see GET /sitemap/companies). Built per request from the API's CDN-cached list, so
 * it follows the data without a redeploy and never needs the API at build time.
 */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  await connection();
  const pages: MetadataRoute.Sitemap = [
    { url: `${SITE_URL}/`, changeFrequency: "daily", priority: 1 },
    { url: `${SITE_URL}/jobs`, changeFrequency: "daily", priority: 0.9 },
    { url: `${SITE_URL}/new`, changeFrequency: "daily", priority: 0.8 },
    { url: `${SITE_URL}/about`, changeFrequency: "monthly", priority: 0.5 },
    { url: `${SITE_URL}/pricing`, changeFrequency: "monthly", priority: 0.4 },
    // Landing pages for "<role> jobs with visa sponsorship in <country>" searches.
    ...LANDING_COUNTRIES.flatMap((c) => [
      { url: SITE_URL + landingHref(c.code)!, changeFrequency: "daily" as const, priority: 0.8 },
      ...ROLE_TYPES.map((r) => ({ url: SITE_URL + landingHref(c.code, r.key)!, changeFrequency: "daily" as const, priority: 0.7 })),
    ]),
  ];
  const companies = await api.sitemapCompanies().catch(() => []);
  return [
    ...pages,
    ...companies.map((c) => ({
      url: SITE_URL + companyHref(c.id, c.name),
      lastModified: c.updated_at,
      changeFrequency: "weekly" as const,
      priority: 0.6,
    })),
  ];
}
