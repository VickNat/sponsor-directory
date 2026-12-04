import type { Metadata } from "next";

import { Landing } from "@/components/Landing";

export const metadata: Metadata = { alternates: { canonical: "/" } };

// Prerendered with its data (see Landing). Visitors who picked a "Working in" country are sent to
// their country's prerendered variant (/landing/gb...) by proxy.ts, so nobody waits on the API.
export default function Home() {
  return <Landing country="" />;
}
