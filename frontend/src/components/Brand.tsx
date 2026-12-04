import Link from "next/link";

export const BRAND = "Landfall";
export const TAGLINE = "Jobs at employers that can sponsor your visa";

/** The Landfall mark: a sun arc rising over the horizon, with the shoreline below. */
export function Mark({ className = "h-6 w-6" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <path d="M7.5 18.5a8.5 8.5 0 0 1 17 0" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M3.5 18.5h25" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M9 23.5h14" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" opacity="0.55" />
    </svg>
  );
}

/** Mark + wordmark, linking home. */
export function BrandLink({ size = "md" }: { size?: "md" | "lg" }) {
  const lg = size === "lg";
  return (
    <Link
      href="/"
      aria-label={`${BRAND}, home`}
      className="group inline-flex items-center gap-2 rounded-md text-fg outline-offset-4"
    >
      <Mark className={`${lg ? "h-8 w-8" : "h-7 w-7"} text-accent transition-transform group-hover:-translate-y-px`} />
      <span className={`font-serif font-medium leading-none tracking-[-0.01em] ${lg ? "text-[1.9rem]" : "text-[1.6rem]"}`}>{BRAND}</span>
    </Link>
  );
}
