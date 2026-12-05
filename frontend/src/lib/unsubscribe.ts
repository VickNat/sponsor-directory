import "server-only";

import { API_URL } from "@/lib/api";

/** Turn off one alert's emails, by the token in the email's link. */
export async function unsubscribeAlert(token: string): Promise<boolean> {
  const res = await fetch(`${API_URL}/alerts/${encodeURIComponent(token)}/unsubscribe`, { method: "POST", cache: "no-store" })
    .catch(() => null);
  return Boolean(res?.ok);
}
