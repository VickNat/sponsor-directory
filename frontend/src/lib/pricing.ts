/**
 * Draft Pro prices: passes, not subscriptions (a job search ends; a pass runs out and you're back
 * on Free with everything kept). Prices follow where the visitor is, so Pro stays affordable
 * where salaries are lower. Tiers loosely follow the World Bank's income groups; adjust freely.
 * Shown in US dollars for now; the payment provider will charge in local currency.
 */
export type Tier = "A" | "B" | "C";

// High income.
const A = new Set(("US CA GB IE FR DE NL BE LU DK SE NO FI IS CH LI AT IT ES PT GR MT CY SI EE LV LT CZ SK PL HR HU " +
  "RO AU NZ JP KR SG HK MO TW IL AE SA QA KW BH OM BN UY CL PA AD MC SM").split(" "));
// Upper-middle income.
const B = new Set(("CN BR MX AR TR RU BG RS MY TH ZA CO PE CR DO EC KZ AZ AM GE AL MK ME BA BY BW NA MU JM GT PY " +
  "ID IQ LY DZ MV FJ GA GQ XK MD SR GY BZ TM").split(" "));

export function tierFor(country: string): Tier {
  const c = country.toUpperCase();
  return A.has(c) ? "A" : B.has(c) ? "B" : c ? "C" : "A";
}

export type Pass = { key: "month" | "quarter"; label: string; days: number; price: Record<Tier, number>; note?: string };

export const PASSES: Pass[] = [
  { key: "month", label: "1 month", days: 30, price: { A: 9, B: 5, C: 3 } },
  { key: "quarter", label: "3 months", days: 90, price: { A: 19, B: 11, C: 6 }, note: "Most job searches take a few months" },
];
