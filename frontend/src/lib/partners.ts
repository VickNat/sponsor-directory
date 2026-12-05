import "server-only";

import { currentPlan } from "@/lib/plan";

/**
 * Partner links: services people moving for a job need (English tests, money transfer, health
 * cover, housing), shown in a few high-intent places and always labelled "Partner". Each one goes
 * through /go/<key> so clicks are counted (daily totals only, see the API's partner_clicks).
 *
 * To earn from a partner, join its affiliate programme and put your affiliate link in `url`.
 * Placements are off unless NEXT_PUBLIC_PARTNERS=1 (the footer link and /partners too), and
 * Pro members never see them.
 */
export const PARTNERS_ENABLED = process.env.NEXT_PUBLIC_PARTNERS === "1";

export type Placement = "job_preview" | "jobs_list" | "company" | "offer" | "partners_page";

export type Partner = {
  key: string; // the /go/<key> slug: lowercase letters, digits and dashes
  name: string;
  kind: string; // shown on the disclosure page
  countries: string[]; // where it's relevant; [] = everywhere
  headline: string;
  blurb: string;
  cta: string;
  url: string;
};

export const PARTNERS: Partner[] = [
  {
    key: "ielts",
    name: "IELTS for UKVI",
    kind: "English test",
    countries: ["GB"],
    headline: "Need to prove your English for a UK visa?",
    blurb: "The Skilled Worker visa asks for English at level B1 unless you’re exempt. IELTS for UKVI is one of the approved tests.",
    cta: "Book IELTS for UKVI",
    url: "https://ielts.org/",
  },
  {
    key: "housinganywhere",
    name: "HousingAnywhere",
    kind: "Housing",
    countries: ["NL", "DK"],
    headline: "Find a place before you move",
    blurb: "Rooms and flats you can rent from abroad, for the first months in a new city.",
    cta: "Search homes",
    url: "https://housinganywhere.com/",
  },
  {
    key: "wise",
    name: "Wise",
    kind: "Money transfer",
    countries: [],
    headline: "Move your money for less",
    blurb: "Hold and convert pounds, euros, kroner and dollars at the mid-market rate, with a card that works in all four countries.",
    cta: "Open a Wise account",
    url: "https://wise.com/",
  },
  {
    key: "safetywing",
    name: "SafetyWing",
    kind: "Health insurance",
    countries: [],
    headline: "Covered while you move",
    blurb: "Travel medical insurance for the weeks before your new job’s or country’s health cover starts.",
    cta: "See SafetyWing",
    url: "https://safetywing.com/",
  },
];

/** Partner placements show for this visitor: switched on, and not a Pro member. */
export async function partnersOn(): Promise<boolean> {
  if (!PARTNERS_ENABLED) return false;
  return (await currentPlan())?.limits.partners ?? true;
}

/** Partners relevant to these countries, the country-specific ones first. */
export function partnersFor(countries: string[]): Partner[] {
  const local = PARTNERS.filter((p) => p.countries.some((c) => countries.includes(c)));
  return [...local, ...PARTNERS.filter((p) => !p.countries.length)];
}

/** One partner for a placement, rotating with `seed` (e.g. a job id) so pages vary. */
export function pickPartner(countries: string[], seed: number): Partner {
  const options = partnersFor(countries);
  return options[Math.abs(seed) % options.length];
}

export function goHref(p: Partner, placement: Placement, country = ""): string {
  return `/go/${p.key}?p=${placement}${country ? `&c=${country}` : ""}`;
}
