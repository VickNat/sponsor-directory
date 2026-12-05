import type { Metadata } from "next";

import { Suspense } from "react";

import { LandingSkeleton, landingTitle, VisaJobsLanding } from "@/components/VisaJobsLanding";
import { LANDING_COUNTRIES } from "@/lib/landing";
import { ROLE_TYPES } from "@/lib/roles";

type Props = { params: Promise<{ country: string; role: string }> };

export function generateStaticParams() {
  return LANDING_COUNTRIES.flatMap((c) => ROLE_TYPES.map((r) => ({ country: c.slug, role: r.slug })));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { country, role } = await params;
  const title = landingTitle(country, role);
  if (!title) return { title: "Not found" };
  return {
    title,
    description: `${title}: open roles at employers licensed to sponsor work visas, from their own job boards, checked daily against official sponsor registers.`,
    alternates: { canonical: `/visa-sponsorship-jobs/${country}/${role}` },
  };
}

export default function Page({ params }: Props) {
  return (
    <Suspense fallback={<LandingSkeleton />}>
      {params.then(({ country, role }) => <VisaJobsLanding countrySlug={country} roleSlug={role} />)}
    </Suspense>
  );
}
