import "server-only";

import path from "node:path";

import { betterAuth } from "better-auth";
import { nextCookies } from "better-auth/next-js";
import { magicLink } from "better-auth/plugins";
import { Pool } from "pg";

import { emailLinksEnabled, googleEnabled } from "@/lib/auth-config";

/**
 * Accounts (Better Auth). Users and sessions live in the same database as the directory: Neon in
 * production (DATABASE_URL), the backend's SQLite file locally. The tables are created by the
 * backend's Alembic migrations (0012), with snake_case columns mapped below; the API reads
 * auth_session to know who is calling.
 *
 * Import this only when `authConfigured` (lib/auth-config) is true: it opens the database.
 *
 * Sign-in methods switch on with configuration:
 * - Google: GOOGLE_CLIENT_ID + GOOGLE_CLIENT_SECRET.
 * - Email magic links: an email provider (not set up yet, it needs a domain). Locally,
 *   AUTH_DEV_EMAIL_LINKS=1 prints the link to the server log instead.
 */

const url = process.env.DATABASE_URL ?? "";
const database = url.startsWith("postgres")
  ? new Pool({ connectionString: url, max: 3 })
  : new (await import("node:sqlite")).DatabaseSync(
      process.env.AUTH_SQLITE_PATH ?? path.join(process.cwd(), "..", "backend", "data", "sponsors.db"),
    );


export const auth = betterAuth({
  appName: "Landfall",
  baseURL: process.env.BETTER_AUTH_URL,
  secret: process.env.BETTER_AUTH_SECRET,
  database,
  user: {
    modelName: "auth_user",
    fields: { emailVerified: "email_verified", createdAt: "created_at", updatedAt: "updated_at" },
    deleteUser: { enabled: true }, // people can delete their account themselves (/account)
  },
  session: {
    modelName: "auth_session",
    fields: {
      userId: "user_id", expiresAt: "expires_at", ipAddress: "ip_address", userAgent: "user_agent",
      createdAt: "created_at", updatedAt: "updated_at",
    },
    expiresIn: 60 * 60 * 24 * 30, // 30 days: people come back to check on applications
    updateAge: 60 * 60 * 24,
  },
  account: {
    modelName: "auth_account",
    fields: {
      userId: "user_id", accountId: "account_id", providerId: "provider_id", accessToken: "access_token",
      refreshToken: "refresh_token", idToken: "id_token", accessTokenExpiresAt: "access_token_expires_at",
      refreshTokenExpiresAt: "refresh_token_expires_at", createdAt: "created_at", updatedAt: "updated_at",
    },
  },
  verification: {
    modelName: "auth_verification",
    fields: { expiresAt: "expires_at", createdAt: "created_at", updatedAt: "updated_at" },
  },
  socialProviders: googleEnabled
    ? {
        google: {
          clientId: process.env.GOOGLE_CLIENT_ID as string,
          clientSecret: process.env.GOOGLE_CLIENT_SECRET as string,
          prompt: "select_account",
        },
      }
    : {},
  plugins: [
    magicLink({
      disableSignUp: !emailLinksEnabled,
      sendMagicLink: async ({ email, url: link }) => {
        if (!emailLinksEnabled) throw new Error("Email sign-in isn't available yet.");
        // No email provider yet (it needs a domain): show the link in the dev server log.
        console.info(`\n[auth] Sign-in link for ${email}:\n${link}\n`);
      },
    }),
    nextCookies(), // must be last: lets server actions set the session cookie
  ],
});

export type Session = typeof auth.$Infer.Session;
