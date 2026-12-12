// Shared layout for link-preview images (opengraph-image routes): logo, title, one line, chips.
export const OG_SIZE = { width: 1200, height: 630 };
const INK = "#15171a";
const MUTED = "#5e626a";
const ACCENT = "#0e5a47";

export type OgChip = { label: string; tone?: "accent" | "plain" };

export function OgCard({ eyebrow, title, line, chips = [], footer }: {
  eyebrow?: string; title: string; line?: string; chips?: OgChip[]; footer?: string;
}) {
  return (
    <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between", padding: "72px 80px", background: "#f6f4ee", color: INK }}>
      <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
        <svg width="52" height="52" viewBox="0 0 32 32" fill="none">
          <path d="M7.5 18.5a8.5 8.5 0 0 1 17 0" stroke={ACCENT} strokeWidth="2.4" strokeLinecap="round" />
          <path d="M3.5 18.5h25" stroke={ACCENT} strokeWidth="2.4" strokeLinecap="round" />
          <path d="M9 23.5h14" stroke={ACCENT} strokeWidth="2.4" strokeLinecap="round" opacity="0.55" />
        </svg>
        <div style={{ fontSize: 40, fontWeight: 700, letterSpacing: -1 }}>Landfall</div>
        {eyebrow && <div style={{ marginLeft: 12, fontSize: 26, color: MUTED }}>{eyebrow}</div>}
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
        <div style={{ fontSize: title.length > 60 ? 54 : title.length > 32 ? 66 : 84, fontWeight: 700, lineHeight: 1.04, letterSpacing: -2, maxWidth: 1040 }}>
          {title.length > 110 ? `${title.slice(0, 107)}…` : title}
        </div>
        {line && <div style={{ fontSize: 32, color: MUTED }}>{line}</div>}
        {chips.length > 0 && (
          <div style={{ display: "flex", gap: 14 }}>
            {chips.map((c) => (
              <div key={c.label} style={{
                display: "flex", fontSize: 28, fontWeight: 600, padding: "6px 20px", borderRadius: 999,
                ...(c.tone === "accent" ? { background: "#e3efea", color: ACCENT } : { border: `2px solid ${INK}` }),
              }}>
                {c.label}
              </div>
            ))}
          </div>
        )}
      </div>
      <div style={{ display: "flex", fontSize: 26, color: MUTED }}>{footer ?? "Jobs at employers that can sponsor your work visa · landfall.works"}</div>
    </div>
  );
}
