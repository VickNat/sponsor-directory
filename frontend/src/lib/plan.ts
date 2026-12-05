import "server-only";

import { cache } from "react";

import { getViewer, userApi } from "@/lib/viewer";

export type PlanLimits = {
  alerts: number;
  watched: number;
  daily_email: boolean;
  csv_rows: number;
  api_per_day: number;
  partners: boolean;
};
export type MyPlan = { plan: "free" | "pro"; period_end: string | null; limits: PlanLimits; on_waitlist: boolean };

/** The signed-in visitor's plan, once per request; null when signed out (or the API is down). */
export const currentPlan = cache(async (): Promise<MyPlan | null> => {
  const viewer = await getViewer();
  if (!viewer) return null;
  return userApi<MyPlan>(viewer, "GET", "/me/plan").catch(() => null);
});

/** Free limits, for signed-out visitors and the pricing page (the API's app/plans.py). */
export const FREE = { alerts: 3, watched: 10, csv_rows: 500, api_per_day: 1000 };
export const PRO = { alerts: 20, watched: 100, csv_rows: 10_000, api_per_day: 10_000 };
