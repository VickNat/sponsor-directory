"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState, useTransition } from "react";

import type { Suggestion } from "@/app/api/suggest/route";
import { rememberList } from "@/components/BackLink";
import type { Filters } from "@/lib/api";
import { byCountryOrder, countryShort, filtersToQuery } from "@/lib/format";
import { companyHref } from "@/lib/slug";

/**
 * The hero search: an ARIA combobox. Typing shows the best few companies (pick one to open it);
 * Enter, or "See all results", searches the whole directory.
 */
export function SearchBox({ filters }: { filters: Filters }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [value, setValue] = useState(filters.q);
  const [seenQ, setSeenQ] = useState(filters.q);
  const [items, setItems] = useState<Suggestion[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const listId = useId();
  const inputRef = useRef<HTMLInputElement>(null);

  // Adopt the URL's q when it changes for another reason (back button, clearing a filter chip).
  if (filters.q !== seenQ) {
    setSeenQ(filters.q);
    setValue(filters.q);
  }

  const term = value.trim();
  useEffect(() => {
    if (term.length < 2) return;
    const ctrl = new AbortController();
    const t = setTimeout(async () => {
      try {
        const res = await fetch(`/api/suggest?q=${encodeURIComponent(term)}`, { signal: ctrl.signal });
        if (res.ok) {
          setItems((await res.json()) as Suggestion[]);
          setActive(-1);
        }
      } catch {
        /* aborted by the next keystroke, or offline: keep the last list */
      }
    }, 120);
    return () => {
      clearTimeout(t);
      ctrl.abort();
    };
  }, [term]);

  const shown = term.length >= 2 ? items : [];
  const options = shown.length ? shown.length + 1 : 0; // + "See all results"
  const expanded = open && options > 0;

  function search(q: string) {
    setOpen(false);
    inputRef.current?.blur();
    startTransition(() => router.replace("/" + filtersToQuery({ ...filters, q, page: 1 }), { scroll: false }));
  }

  function openCompany(id: number, name: string) {
    setOpen(false);
    rememberList();
    router.push(companyHref(id, name));
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown" && options) {
      e.preventDefault();
      setOpen(true);
      setActive((i) => (i + 1) % options);
    } else if (e.key === "ArrowUp" && options) {
      e.preventDefault();
      setActive((i) => (i <= 0 ? options - 1 : i - 1));
    } else if (e.key === "Escape") {
      setOpen(false);
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (expanded && active >= 0 && active < shown.length) openCompany(shown[active].id, shown[active].name);
      else search(term);
    }
  }

  return (
    <form role="search" onSubmit={(e) => e.preventDefault()} className="relative">
      <label htmlFor="q" className="sr-only">
        Search companies
      </label>
      <svg
        className="pointer-events-none absolute left-5 top-1/2 -translate-y-1/2 text-muted"
        width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"
      >
        <circle cx="11" cy="11" r="7" />
        <path d="m20 20-3.5-3.5" />
      </svg>
      <input
        ref={inputRef}
        id="q"
        type="search"
        role="combobox"
        aria-expanded={expanded}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={expanded && active >= 0 ? `${listId}-${active}` : undefined}
        value={value}
        onChange={(e) => {
          setValue(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
        placeholder="Search a company, e.g. Google, Deloitte or Booking.com"
        autoComplete="off"
        enterKeyHint="search"
        maxLength={100}
        className="h-14 w-full rounded-2xl border border-border bg-surface pl-14 pr-12 text-base text-fg shadow-[0_1px_2px_rgba(0,0,0,0.04)] placeholder:text-muted/80 focus-visible:border-accent focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-accent/15 [&::-webkit-search-cancel-button]:hidden"
      />
      {pending ? (
        <span
          className="absolute right-5 top-1/2 h-4 w-4 -translate-y-1/2 animate-spin rounded-full border-2 border-border border-t-accent"
          aria-label="Searching"
        />
      ) : (
        value && (
          <button
            type="button"
            onClick={() => {
              setValue("");
              setItems([]);
              if (filters.q) search("");
              inputRef.current?.focus();
            }}
            aria-label="Clear search"
            className="absolute right-3 top-1/2 inline-flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-full text-muted hover:bg-subtle hover:text-fg"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
              <path d="M6 6l12 12M18 6 6 18" />
            </svg>
          </button>
        )
      )}

      <ul
        id={listId}
        role="listbox"
        aria-label="Matching companies"
        hidden={!expanded}
        className="absolute inset-x-0 top-full z-20 mt-2 overflow-hidden rounded-2xl border border-border bg-surface py-1.5 shadow-[0_12px_32px_-12px_rgba(0,0,0,0.25)]"
      >
        {shown.map((s, i) => (
          <li
            key={s.id}
            id={`${listId}-${i}`}
            role="option"
            aria-selected={active === i}
            onMouseDown={(e) => e.preventDefault()} // keep focus: the click below still fires
            onClick={() => openCompany(s.id, s.name)}
            onMouseEnter={() => setActive(i)}
            className={`flex cursor-pointer items-center justify-between gap-4 px-5 py-2.5 ${active === i ? "bg-subtle" : ""}`}
          >
            <span className="min-w-0 truncate text-fg">
              {s.name}
              {s.lists.length > 0 && <span className="ml-2 text-xs text-accent">well-known</span>}
            </span>
            <span className="shrink-0 text-xs tabular-nums tracking-wide text-muted">
              {[...s.countries].sort(byCountryOrder).map(countryShort).join(" · ") || "not sponsoring now"}
            </span>
          </li>
        ))}
        <li
          id={`${listId}-${shown.length}`}
          role="option"
          aria-selected={active === shown.length}
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => search(term)}
          onMouseEnter={() => setActive(shown.length)}
          className={`mt-1 cursor-pointer border-t border-border px-5 py-2.5 text-sm text-accent ${active === shown.length ? "bg-subtle" : ""}`}
        >
          See all results for “{term}” <span aria-hidden="true">→</span>
        </li>
      </ul>
    </form>
  );
}
