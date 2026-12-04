import { ImageResponse } from "next/og";

export const alt = "Landfall: jobs at employers that can sponsor your visa";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

// The link preview for the site: paper background, the mark, the name and what it does.
export default function OpengraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between",
          padding: "72px 80px", background: "#f6f4ee", color: "#15171a",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
          <svg width="72" height="72" viewBox="0 0 32 32" fill="none">
            <path d="M7.5 18.5a8.5 8.5 0 0 1 17 0" stroke="#0e5a47" strokeWidth="2.4" strokeLinecap="round" />
            <path d="M3.5 18.5h25" stroke="#0e5a47" strokeWidth="2.4" strokeLinecap="round" />
            <path d="M9 23.5h14" stroke="#0e5a47" strokeWidth="2.4" strokeLinecap="round" opacity="0.55" />
          </svg>
          <div style={{ fontSize: 56, fontWeight: 700, letterSpacing: -1 }}>Landfall</div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <div style={{ fontSize: 68, fontWeight: 700, lineHeight: 1.05, letterSpacing: -2, maxWidth: 900 }}>
            Find work abroad, with an employer that can sponsor you
          </div>
          <div style={{ fontSize: 32, color: "#5e626a" }}>United Kingdom · Netherlands · Denmark · United States</div>
        </div>
        <div style={{ display: "flex", fontSize: 24, color: "#5e626a" }}>Open roles at licensed sponsors, from official government registers</div>
      </div>
    ),
    size,
  );
}
