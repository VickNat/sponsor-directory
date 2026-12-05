// Company URLs: /companies/123-goldman-sachs. The number is what identifies the company; the name
// part is for people and search engines, so a renamed company's old links still resolve.

const MAX_SLUG = 60;

export function slugify(name: string): string {
  const s = name
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "") // accents
    .toLowerCase()
    .replace(/&/g, " and ")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return s.length > MAX_SLUG ? s.slice(0, MAX_SLUG).replace(/-[^-]*$/, "") || s.slice(0, MAX_SLUG) : s;
}

export function companySlug(id: number, name: string): string {
  const s = slugify(name);
  return s ? `${id}-${s}` : String(id);
}

export const companyHref = (id: number, name: string) => `/companies/${companySlug(id, name)}`;

/** The id in "123-goldman-sachs" or "123"; null when the segment isn't a company URL. Any text
 * after the id is accepted (old names, hand-typed capitals); the page's canonical URL fixes it. */
export function parseCompanySlug(segment: string): string | null {
  const m = /^(\d{1,10})(?:-[\s\S]*)?$/.exec(segment);
  return m ? m[1] : null;
}

/** Role URLs: /jobs/12345-senior-backend-engineer-stripe (the id identifies it; the rest is for people). */
export function jobHref(id: number, title: string, company: string): string {
  const s = slugify(`${title} ${company}`);
  return `/jobs/${s ? `${id}-${s}` : id}`;
}
