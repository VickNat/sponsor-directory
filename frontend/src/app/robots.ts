import type { MetadataRoute } from "next";

import { SITE_URL } from "@/lib/site";

export default function robots(): MetadataRoute.Robots {
  return {
    // Downloads and the search-as-you-type proxy are not pages.
    rules: { userAgent: "*", allow: "/", disallow: ["/api/", "/export.csv"] },
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
