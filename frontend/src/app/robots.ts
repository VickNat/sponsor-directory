import type { MetadataRoute } from "next";

import { SITE_URL } from "@/lib/site";

export default function robots(): MetadataRoute.Robots {
  return {
    // Downloads, the search-as-you-type proxy, partner redirects and private feeds are not pages.
    rules: { userAgent: "*", allow: "/", disallow: ["/api/", "/export.csv", "/go/", "/feeds/alerts/"] },
    sitemap: [`${SITE_URL}/sitemap.xml`, `${SITE_URL}/sitemap-jobs.xml`],
  };
}
