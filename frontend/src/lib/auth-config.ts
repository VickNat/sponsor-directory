/**
 * Whether accounts are switched on, without touching the database (safe to import anywhere on
 * the server). In production accounts need a Postgres DATABASE_URL and BETTER_AUTH_SECRET; the
 * header's account menu also needs NEXT_PUBLIC_AUTH_ENABLED=1 (read in the browser).
 */
const dbUrl = process.env.DATABASE_URL ?? "";

export const authConfigured =
  Boolean(process.env.BETTER_AUTH_SECRET) && (dbUrl.startsWith("postgres") || process.env.NODE_ENV !== "production");
export const googleEnabled = Boolean(process.env.GOOGLE_CLIENT_ID && process.env.GOOGLE_CLIENT_SECRET);
export const emailLinksEnabled = process.env.AUTH_DEV_EMAIL_LINKS === "1" && process.env.NODE_ENV !== "production";
