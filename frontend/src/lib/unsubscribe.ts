import "server-only";

import { apiHref } from "@/lib/api";

/** Turn off one alert's emails, by the token in the email's link. */
export async function unsubscribeAlert(token: string): Promise<boolean> {
  const res = await fetch(apiHref(`/alerts/${encodeURIComponent(token)}/unsubscribe`), { method: "POST", cache: "no-store" })
    .catch(() => null);
  return Boolean(res?.ok);
}
