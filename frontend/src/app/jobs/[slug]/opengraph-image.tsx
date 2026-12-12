import { ImageResponse } from "next/og";
import { connection } from "next/server";

import { api } from "@/lib/api";
import { countryShort } from "@/lib/format";
import { OG_SIZE, OgCard, type OgChip } from "@/lib/og";
import { parseCompanySlug } from "@/lib/slug";

export const alt = "A role at an employer that can sponsor work visas";
export const size = OG_SIZE;
export const contentType = "image/png";

// The link preview for one role: title, company and place, and what it says about sponsorship.
export default async function Image({ params }: { params: Promise<{ slug: string }> }) {
  await connection();
  const id = parseCompanySlug((await params).slug);
  const j = id ? await api.job(id).catch(() => null) : null;
  if (!j) return new ImageResponse(<OgCard title="Jobs at employers that can sponsor your visa" />, size);
  const chips: OgChip[] = [];
  if (j.sponsorship === "offered") chips.push({ label: "Says it sponsors visas", tone: "accent" });
  if (j.licensed_in.length) chips.push({ label: `Licensed in ${j.licensed_in.map(countryShort).join(", ")}` });
  if (j.relocation) chips.push({ label: "Relocation" });
  const place = j.location || j.countries.map(countryShort).join(", ");
  return new ImageResponse(<OgCard title={j.title} line={`${j.company.name} · ${place}`} chips={chips} />, size);
}
