/** Role types and levels, as the API classifies jobs (backend app/jobs/roles.py). The slugs are
 * used in landing-page URLs (/visa-sponsorship-jobs/uk/software-engineering). */
export const ROLE_TYPES = [
  { key: "software", label: "Software engineering", slug: "software-engineering" },
  { key: "data", label: "Data & AI", slug: "data-ai" },
  { key: "infra", label: "Infrastructure & security", slug: "infrastructure-security" },
  { key: "hardware", label: "Hardware & other engineering", slug: "hardware-engineering" },
  { key: "product", label: "Product", slug: "product" },
  { key: "design", label: "Design", slug: "design" },
  { key: "sales", label: "Sales & customer", slug: "sales-customer" },
  { key: "marketing", label: "Marketing", slug: "marketing" },
  { key: "business", label: "Business & operations", slug: "business-operations" },
] as const;

export const LEVELS = [
  { key: "intern", label: "Internship" },
  { key: "entry", label: "Entry level" },
  { key: "mid", label: "Mid-level" },
  { key: "senior", label: "Senior" },
  { key: "lead", label: "Manager & above" },
] as const;

export type RoleKey = (typeof ROLE_TYPES)[number]["key"] | "other";
export type LevelKey = (typeof LEVELS)[number]["key"];

export const roleLabel = (k: string | null | undefined) => ROLE_TYPES.find((r) => r.key === k)?.label ?? null;
export const levelLabel = (k: string | null | undefined) => LEVELS.find((l) => l.key === k)?.label ?? null;
export const isRole = (k: string): k is RoleKey => ROLE_TYPES.some((r) => r.key === k);
export const isLevel = (k: string): k is LevelKey => LEVELS.some((l) => l.key === k);
