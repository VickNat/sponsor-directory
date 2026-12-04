/** A company's initial on a stable colour: a quiet stand-in for a logo (we don't use theirs). */
const TINTS = ["#3b3f8f", "#5b3b8c", "#1f5e73", "#b8452f", "#8a5a3c", "#2f6b4f", "#4a4f8c", "#7a4e2d", "#5a6b2f", "#8c3b5b"];

function tint(name: string): string {
  let h = 0;
  for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return TINTS[h % TINTS.length];
}

const SIZES = { sm: "h-8 w-8 rounded-lg text-[17px]", md: "h-10 w-10 rounded-[10px] text-xl", lg: "h-[76px] w-[76px] rounded-[18px] text-[40px]" };

export function Monogram({ name, size = "md" }: { name: string; size?: keyof typeof SIZES }) {
  const initial = name.replace(/^the\s+/i, "").trim().charAt(0).toUpperCase() || "?";
  return (
    <span
      aria-hidden="true"
      className={`inline-flex shrink-0 items-center justify-center font-serif leading-none text-white ${SIZES[size]}`}
      style={{ background: tint(name) }}
    >
      {initial}
    </span>
  );
}
