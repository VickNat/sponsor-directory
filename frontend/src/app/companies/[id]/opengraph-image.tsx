import { ImageResponse } from "next/og";
import { connection } from "next/server";

import { api, type CompanyDetail } from "@/lib/api";
import { byCountryOrder, countryShort, formatNumber } from "@/lib/format";
import { parseCompanySlug } from "@/lib/slug";

export const alt = "Where this company can sponsor work visas";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const INK = "#15171a";
const MUTED = "#5e626a";
const ACCENT = "#0e5a47";

// The link preview for one company: its name, where it can sponsor, and its US hires.
export default async function Image({ params }: { params: Promise<{ id: string }> }) {
  await connection();
  const id = parseCompanySlug((await params).id);
  let c: CompanyDetail | null = null;
  if (id) c = await api.company(id).catch(() => null);

  const countries = c ? [...new Set(c.countries.filter((p) => p.can_sponsor).map((p) => p.country))].sort(byCountryOrder) : [];
  const us = c?.us?.latest;
  const name = c?.name ?? "Companies that can sponsor your work visa";

  return new ImageResponse(
    (
      <div
        style={{
          width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between",
          padding: "72px 80px", background: "#f6f4ee", color: INK,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <svg width="52" height="52" viewBox="0 0 32 32" fill="none">
            <path d="M7.5 18.5a8.5 8.5 0 0 1 17 0" stroke={ACCENT} strokeWidth="2.4" strokeLinecap="round" />
            <path d="M3.5 18.5h25" stroke={ACCENT} strokeWidth="2.4" strokeLinecap="round" />
            <path d="M9 23.5h14" stroke={ACCENT} strokeWidth="2.4" strokeLinecap="round" opacity="0.55" />
          </svg>
          <div style={{ fontSize: 40, fontWeight: 700, letterSpacing: -1 }}>Landfall</div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
          <div
            style={{
              fontSize: name.length > 28 ? 64 : 88, fontWeight: 700, lineHeight: 1.02, letterSpacing: -2, maxWidth: 1040,
            }}
          >
            {name}
          </div>
          {countries.length > 0 ? (
            <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
              <div style={{ fontSize: 30, color: MUTED, marginRight: 6 }}>Can sponsor in</div>
              {countries.map((cc) => (
                <div
                  key={cc}
                  style={{
                    display: "flex", fontSize: 30, fontWeight: 600, padding: "6px 20px", borderRadius: 999,
                    border: `2px solid ${INK}`,
                  }}
                >
                  {countryShort(cc)}
                </div>
              ))}
            </div>
          ) : (
            <div style={{ fontSize: 30, color: MUTED }}>Work visa sponsorship, from official government data</div>
          )}
        </div>

        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", fontSize: 26, color: MUTED }}>
          <div style={{ display: "flex" }}>
            {us && us.approvals_new > 0 ? (
              <span>
                <span style={{ color: INK, fontWeight: 700 }}>{formatNumber(us.approvals_new)}</span>
                &nbsp;new US H-1B hires in FY{us.year}
              </span>
            ) : (
              "Official sponsor registers and USCIS data"
            )}
          </div>
          <div style={{ display: "flex" }}>Who can sponsor, not who’s hiring</div>
        </div>
      </div>
    ),
    size,
  );
}
