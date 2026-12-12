"use server";

import type { Alert, AlertFilters, SavedJob, SavedStatus } from "@/lib/api";
import { getViewer, userApi, UserApiError } from "@/lib/viewer";

/** Server actions for the signed-in features. Each returns a small result instead of throwing,
 * so buttons can show "sign in" or an error inline. */
export type Result<T = undefined> = { ok: true; data?: T } | { ok: false; signin?: boolean; error?: string };

async function run<T>(fn: (v: NonNullable<Awaited<ReturnType<typeof getViewer>>>) => Promise<T>): Promise<Result<T>> {
  const viewer = await getViewer();
  if (!viewer) return { ok: false, signin: true };
  try {
    return { ok: true, data: await fn(viewer) };
  } catch (e) {
    if (e instanceof UserApiError && e.status === 401) return { ok: false, signin: true };
    return { ok: false, error: e instanceof Error ? e.message : "Something went wrong." };
  }
}

export async function saveJob(jobId: number) {
  return run((v) => userApi<SavedJob>(v, "POST", `/me/saved/${jobId}`));
}

export async function updateSaved(savedId: number, patch: { status?: SavedStatus; notes?: string }) {
  return run((v) => userApi<SavedJob>(v, "PATCH", `/me/saved/${savedId}`, patch));
}

export async function removeSaved(savedId: number) {
  return run((v) => userApi<undefined>(v, "DELETE", `/me/saved/${savedId}`));
}

export async function setHidden(jobId: number, hidden: boolean) {
  return run((v) => userApi<undefined>(v, hidden ? "POST" : "DELETE", `/me/hidden/${jobId}`));
}

export async function setWatching(companyId: number, watching: boolean) {
  return run((v) => userApi<undefined>(v, watching ? "PUT" : "DELETE", `/me/watching/${companyId}`));
}

export async function createAlert(filters: AlertFilters) {
  return run((v) => userApi<Alert>(v, "POST", "/me/alerts", filters));
}

export async function updateAlert(alertId: number, patch: { email: Alert["email"] }) {
  return run((v) => userApi<Alert>(v, "PATCH", `/me/alerts/${alertId}`, patch));
}

export async function deleteAlert(alertId: number) {
  return run((v) => userApi<undefined>(v, "DELETE", `/me/alerts/${alertId}`));
}

/** The user has looked at one alert's or company's new roles, or (no argument) all of them. */
export async function markSeen(what: { alert_id?: number; company_id?: number } = {}) {
  return run((v) => userApi<undefined>(v, "POST", "/me/inbox/seen", what));
}

/** For the header badge. Quiet when signed out or anything fails. */
export async function inboxCount(): Promise<number> {
  const r = await run((v) => userApi<{ new: number }>(v, "GET", "/me/inbox/count"));
  return r.ok ? (r.data?.new ?? 0) : 0;
}

export type ApiKeyInfo = { id: number; name: string; prefix: string; created_at: string; last_used_at: string | null };

export async function createApiKey(name: string) {
  return run((v) => userApi<ApiKeyInfo & { key: string }>(v, "POST", "/me/api-keys", { name }));
}

export async function revokeApiKey(keyId: number) {
  return run((v) => userApi<undefined>(v, "DELETE", `/me/api-keys/${keyId}`));
}

export async function setWaitlist(on: boolean, country = "") {
  return run((v) => userApi<undefined>(v, on ? "POST" : "DELETE", "/me/plan/waitlist", on ? { country } : undefined));
}

/** A Dodo checkout for a Pro pass; the button sends the buyer to the returned url. */
export async function startCheckout(pass: "month" | "quarter") {
  const { headers } = await import("next/headers");
  const country = (await headers()).get("x-vercel-ip-country") ?? "";
  return run((v) => userApi<{ url: string }>(v, "POST", "/me/billing/checkout", { pass, country }));
}
