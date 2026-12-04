import Link from "next/link";

import { BrandLink } from "@/components/Brand";
import { ThemeToggle } from "@/components/ThemeToggle";
import { countryName } from "@/lib/format";
import { SOURCES } from "@/lib/routes";

const navLink =
  "rounded-md px-3 py-2 text-sm text-muted transition-colors hover:text-fg focus-visible:outline-2 focus-visible:outline-offset-2";

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-30 border-b border-border/70 bg-bg/80 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        <BrandLink />
        <nav aria-label="Site" className="flex items-center gap-1">
          <Link href="/jobs" className={navLink}>
            Jobs
          </Link>
          <Link href="/new" className={navLink}>
            New<span className="hidden sm:inline"> sponsors</span>
          </Link>
          <Link href="/about" className={navLink}>
            About
          </Link>
          <ThemeToggle />
        </nav>
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="mt-24 border-t border-border">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-12 text-sm sm:grid-cols-[1.3fr_1fr_0.6fr] sm:px-6">
        <div>
          <BrandLink />
          <p className="mt-4 max-w-sm leading-relaxed text-muted">
            Companies that can sponsor your work visa, from official government data.{" "}
            <span className="text-fg">A listing means a company can sponsor, not that it will:</span> open roles
            come from companies’ own job boards, and each says what its posting says about visas.
          </p>
        </div>
        <div>
          <h2 className="text-xs font-medium uppercase tracking-[0.12em] text-muted">Data sources</h2>
          <ul className="mt-4 space-y-2.5">
            {SOURCES.map((s) => (
              <li key={s.country}>
                <a href={s.url} className="text-fg underline-offset-4 hover:underline" rel="noreferrer" target="_blank">
                  {s.publisher.split(" (")[0]}
                </a>
                <span className="text-muted"> · {countryName(s.country)}</span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h2 className="text-xs font-medium uppercase tracking-[0.12em] text-muted">Landfall</h2>
          <ul className="mt-4 space-y-2.5">
            <li>
              <Link href="/jobs" className="text-fg underline-offset-4 hover:underline">
                Jobs at sponsors
              </Link>
            </li>
            <li>
              <Link href="/new" className="text-fg underline-offset-4 hover:underline">
                New sponsors
              </Link>
            </li>
            <li>
              <Link href="/about" className="text-fg underline-offset-4 hover:underline">
                About
              </Link>
            </li>
            <li>
              <Link href="/about#routes" className="text-fg underline-offset-4 hover:underline">
                Visa routes explained
              </Link>
            </li>
          </ul>
        </div>
      </div>
      <p className="mx-auto max-w-6xl px-4 pb-10 text-xs leading-relaxed text-muted sm:px-6">
        Registers are checked daily. Always confirm a company’s status with the official source before relying on it.
      </p>
    </footer>
  );
}
