"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { NAV } from "@/lib/nav";

const isCurrent = (pathname: string, href: string) =>
  href === "/companies" ? pathname === "/companies" || pathname.startsWith("/companies/") : pathname.startsWith(href);

/** Main navigation, marking the current section. `stacked` is the phone menu's list. Reads the
 * URL, so render it inside <Suspense> with <NavLinksStatic> as the fallback. */
export function NavLinks({ stacked = false }: { stacked?: boolean }) {
  return <NavList stacked={stacked} pathname={usePathname()} />;
}

/** The same links before the URL is known (prerendered shell): nothing marked current. */
export function NavLinksStatic({ stacked = false }: { stacked?: boolean }) {
  return <NavList stacked={stacked} pathname="" />;
}

function NavList({ stacked, pathname }: { stacked: boolean; pathname: string }) {
  return (
    <ul className={stacked ? "flex flex-col" : "flex items-center gap-1"}>
      {NAV.map((n) => {
        const on = isCurrent(pathname, n.href);
        return (
          <li key={n.href}>
            <Link
              href={n.href}
              aria-current={on ? "page" : undefined}
              className={
                stacked
                  ? `block rounded-lg px-3 py-3 text-base ${on ? "font-semibold text-accent" : "text-fg"} hover:bg-subtle`
                  : `whitespace-nowrap rounded-md px-3 py-2 text-sm transition-colors ${on ? "font-semibold text-accent" : "font-medium text-fg hover:text-accent"} ${n.href === "/about" && !on ? "text-muted" : ""}`
              }
            >
              {n.label}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
