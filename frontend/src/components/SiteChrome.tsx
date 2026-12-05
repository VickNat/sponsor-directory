import Link from "next/link";
import { Suspense } from "react";

import { AccountMenu } from "@/components/AccountMenu";
import { BrandLink } from "@/components/Brand";
import { CountryPicker } from "@/components/CountryPicker";
import { NavLinks, NavLinksStatic } from "@/components/NavLinks";
import { ThemeToggle } from "@/components/ThemeToggle";
import { LANDING_COUNTRIES, landingHref } from "@/lib/landing";
import { CONTACT_EMAIL } from "@/lib/legal";
import { countryName } from "@/lib/format";
import { NAV } from "@/lib/nav";
import { SOURCES } from "@/lib/routes";

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-bg/90 backdrop-blur-md">
      <div className="mx-auto flex h-[68px] max-w-[1200px] items-center justify-between gap-4 px-4 sm:px-6">
        <BrandLink />
        <nav aria-label="Main" className="hidden md:block">
          <Suspense fallback={<NavLinksStatic />}>
            <NavLinks />
          </Suspense>
        </nav>
        <div className="flex items-center gap-2">
          <div className="hidden md:block">
            <CountryPicker />
          </div>
          <div className="md:hidden">
            <CountryPicker compact />
          </div>
          <div className="hidden md:block">
            <ThemeToggle />
          </div>
          <AccountMenu />
          <MobileMenu />
        </div>
      </div>
    </header>
  );
}

/** Phone menu: a disclosure, so it works before (and without) JavaScript. */
function MobileMenu() {
  return (
    <details className="group relative md:hidden">
      <summary
        aria-label="Menu"
        className="flex h-10 w-10 cursor-pointer list-none items-center justify-center rounded-full border border-border-strong bg-surface [&::-webkit-details-marker]:hidden"
      >
        <svg className="group-open:hidden" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
          <path d="M4 7h16M4 12h16M4 17h16" />
        </svg>
        <svg className="hidden group-open:block" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
          <path d="M6 6l12 12M18 6 6 18" />
        </svg>
      </summary>
      <div className="absolute right-0 z-40 mt-2 w-64 rounded-xl border border-border bg-surface p-2 shadow-[0_16px_40px_-20px_rgba(0,0,0,0.35)]">
        <nav aria-label="Main">
          <Suspense fallback={<NavLinksStatic stacked />}>
            <NavLinks stacked />
          </Suspense>
        </nav>
        <div className="mt-1 flex items-center justify-between border-t border-border px-3 pt-2">
          <span className="text-sm text-muted">Theme</span>
          <ThemeToggle />
        </div>
      </div>
    </details>
  );
}

export function SiteFooter() {
  return (
    <footer className="mt-24 bg-ink text-ink-muted">
      <div className="mx-auto grid max-w-[1200px] gap-10 px-4 py-14 text-sm sm:px-6 md:grid-cols-[1.4fr_1fr_1fr]">
        <div>
          <p className="font-serif text-2xl text-ink-fg">Landfall</p>
          <p className="mt-3 max-w-sm leading-relaxed">
            Jobs at employers that can sponsor your work visa, from official government registers.
          </p>
          <p className="mt-4">
            <a href={`mailto:${CONTACT_EMAIL}`} className="text-ink-fg underline-offset-4 hover:underline">{CONTACT_EMAIL}</a>
          </p>
        </div>
        <div>
          <h2 className="eyebrow text-ink-muted">Landfall</h2>
          <ul className="mt-4 space-y-2.5">
            {NAV.map((n) => (
              <li key={n.href}>
                <Link href={n.href} className="text-ink-fg underline-offset-4 hover:underline">
                  {n.label}
                </Link>
              </li>
            ))}
            {[["/terms", "Terms"], ["/refunds", "Refunds"], ["/privacy", "Privacy"]].map(([href, label]) => (
              <li key={href}>
                <Link href={href} className="text-ink-fg underline-offset-4 hover:underline">
                  {label}
                </Link>
              </li>
            ))}
            {process.env.NEXT_PUBLIC_PARTNERS === "1" && (
              <li>
                <Link href="/partners" className="text-ink-fg underline-offset-4 hover:underline">
                  Partners
                </Link>
              </li>
            )}
          </ul>
        </div>
        <div>
          <h2 className="eyebrow text-ink-muted">Official sources</h2>
          <ul className="mt-4 space-y-2.5">
            {SOURCES.map((s) => (
              <li key={s.country}>
                <a href={s.url} className="text-ink-fg underline-offset-4 hover:underline" rel="noreferrer" target="_blank">
                  {s.publisher.split(" (")[0]}
                </a>
                <span> · {countryName(s.country)}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
      <div className="border-t border-ink-border">
        <p className="mx-auto max-w-[1200px] px-4 pt-6 text-sm sm:px-6">
          <span className="text-ink-muted">Jobs with visa sponsorship in </span>
          {LANDING_COUNTRIES.map((c, i) => (
            <span key={c.code}>
              {i > 0 && <span aria-hidden="true"> · </span>}
              <Link href={landingHref(c.code)!} className="text-ink-fg underline-offset-4 hover:underline">{c.short}</Link>
            </span>
          ))}
        </p>
        <p className="mx-auto max-w-[1200px] px-4 py-6 text-xs leading-relaxed sm:px-6">
          A listing means an employer can sponsor, not that it will. Always confirm with the official source.
        </p>
      </div>
    </footer>
  );
}
