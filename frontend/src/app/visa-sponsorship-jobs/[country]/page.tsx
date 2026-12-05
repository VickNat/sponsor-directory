import type { Metadata } from "next";

import { Suspense } from "react";

import { LandingSkeleton, landingTitle, VisaJobsLanding } from "@/components/VisaJobsLanding";
import { LANDING_COUNTRIES } from "@/lib/landing";

type Props = { params: Promise<{ country: string }> };

export function generateStaticParams() {
  return LANDING_COUNTRIES.map((c) => ({ country: c.slug }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { country } = await params;
  const title = landingTitle(country);
  if (!title) return { title: "Not found" };
  return {
    title,
    description: `${title}: open roles at employers licensed to sponsor work visas, from their own job boards, checked daily against official sponsor registers.`,
    alternates: { canonical: `/visa-sponsorship-jobs/${country}` },
  };
}

export default function Page({ params }: Props) {
  return (
    <Suspense fallback={<LandingSkeleton />}>
      {params.then(({ country }) => <VisaJobsLanding countrySlug={country} />)}
    </Suspense>
  );
}
