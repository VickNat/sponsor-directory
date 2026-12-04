/**
 * The public origin, for canonical URLs, the sitemap and link previews. SITE_URL wins; on Vercel
 * the production domain is known automatically; locally it's the dev server.
 */
export const SITE_URL = (
  process.env.SITE_URL ||
  (process.env.VERCEL_PROJECT_PRODUCTION_URL ? `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}` : "") ||
  "http://localhost:3001"
).replace(/\/$/, "");
