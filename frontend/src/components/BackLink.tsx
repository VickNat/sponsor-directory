"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

const KEY = "landfall:list"; // the filtered list a company page was opened from

function remember(url: string) {
  try {
    sessionStorage.setItem(KEY, url);
  } catch {
    /* storage blocked: the back link just goes home */
  }
}

/** Remembers the list URL whenever a company is opened from it (any link to /companies/...). */
export function ListMemory() {
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      const a = (e.target as Element | null)?.closest?.('a[href^="/companies/"]');
      if (a) remember(location.pathname + location.search);
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, []);
  return null;
}

export const rememberList = () => remember(location.pathname + location.search);

/** "Back to results": returns to the exact list (filters and scroll) when we came from one. */
export function BackLink({ fallbackHref = "/companies", fallbackLabel = "All companies" }: { fallbackHref?: string; fallbackLabel?: string } = {}) {
  const router = useRouter();
  const [list, setList] = useState<string | null>(null);
  useEffect(() => {
    try {
      // Read after hydration: sessionStorage doesn't exist on the server.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setList(sessionStorage.getItem(KEY));
    } catch {
      /* storage blocked */
    }
  }, []);
  return (
    <Link
      href={list ?? fallbackHref}
      onClick={(e) => {
        if (list && window.history.length > 1) {
          e.preventDefault();
          router.back(); // restores the list's scroll position too
        }
      }}
      className="inline-flex items-center gap-1.5 text-sm text-muted underline-offset-4 hover:text-fg hover:underline"
    >
      <span aria-hidden="true">←</span> {list ? "Back to results" : fallbackLabel}
    </Link>
  );
}
