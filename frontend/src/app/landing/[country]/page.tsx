import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { Landing } from "@/components/Landing";
import { PREF_COUNTRIES } from "@/lib/prefs";

/** The home page for one "Working in" country. proxy.ts serves it at "/" (a rewrite), so it has
 * no URL of its own worth indexing. */
export const metadata: Metadata = { alternates: { canonical: "/" }, robots: { index: false, follow: true } };

export function generateStaticParams() {
  return PREF_COUNTRIES.map((c) => ({ country: c.toLowerCase() }));
}

export default async function CountryLanding({ params }: { params: Promise<{ country: string }> }) {
  const country = (await params).country.toUpperCase();
  if (!(PREF_COUNTRIES as readonly string[]).includes(country)) notFound();
  return <Landing country={country} />;
}
