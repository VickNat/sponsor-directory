import { ImageResponse } from "next/og";
import { connection } from "next/server";

import { landingTitle } from "@/components/VisaJobsLanding";
import { api } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { parseJobFilters } from "@/lib/jobs";
import { landingCountry, landingRole } from "@/lib/landing";
import { OG_SIZE, OgCard } from "@/lib/og";

export const alt = "Jobs with visa sponsorship";
export const size = OG_SIZE;
export const contentType = "image/png";

export default async function Image({ params }: { params: Promise<{ country: string; role: string }> }) {
  await connection();
  const { country, role } = await params;
  const title = landingTitle(country, role) ?? "Jobs with visa sponsorship";
  const c = landingCountry(country);
  const page = c ? await api.jobs({ ...parseJobFilters({}), country: c.code, role: landingRole(role)?.key ?? "" }, 1).catch(() => null) : null;
  const line = page ? `${formatNumber(page.total)} open roles at employers licensed to sponsor` : "Open roles at licensed visa sponsors";
  return new ImageResponse(<OgCard title={title} line={line} chips={[{ label: "Checked daily against official registers", tone: "accent" }]} />, size);
}
