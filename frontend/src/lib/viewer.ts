import "server-only";

import { cookies, headers } from "next/headers";

import { API_URL } from "@/lib/api";
import { authConfigured } from "@/lib/auth-config";

export type Viewer = { token: string; user: { id: string; name: string; email: string; image?: string | null } };

const SESSION_COOKIES = ["better-auth.session_token", "__Secure-better-auth.session_token"];

/**
 * The signed-in visitor, or null. Cheap for everyone else: without a session cookie it never
 * loads the auth library or touches the database. Reading cookies makes the caller request-time.
 */
export async function getViewer(): Promise<Viewer | null> {
  if (!authConfigured) return null;
  const jar = await cookies();
  if (!SESSION_COOKIES.some((n) => jar.has(n))) return null;
  const { auth } = await import("@/lib/auth");
  const s = await auth.api.getSession({ headers: await headers() });
  return s ? { token: s.session.token, user: s.user } : null;
}

export class UserApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

/** Call the API as the viewer. Personal data: never cached anywhere. */
export async function userApi<T>(viewer: Viewer, method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(API_URL + path, {
    method,
    cache: "no-store",
    headers: { Authorization: `Bearer ${viewer.token}`, ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let detail = `The API returned ${res.status}.`;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* not JSON */
    }
    throw new UserApiError(detail, res.status);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}
