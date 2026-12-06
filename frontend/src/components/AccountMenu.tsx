"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { inboxCount } from "@/app/actions/me";

import { authClient } from "@/lib/auth-client";

/** "Sign in", or the signed-in person's initial with a small menu. Loads after the page, so it
 * never delays it. Hidden until accounts are switched on (NEXT_PUBLIC_AUTH_ENABLED=1). */
export function AccountMenu() {
  return process.env.NEXT_PUBLIC_AUTH_ENABLED === "1" ? <AccountMenuInner /> : null;
}

function AccountMenuInner() {
  const { data, isPending } = authClient.useSession();
  const router = useRouter();
  const ref = useRef<HTMLDetailsElement>(null);
  const [fresh, setFresh] = useState(0);
  const userId = data?.user.id;
  useEffect(() => {
    if (!userId) return;
    let live = true;
    inboxCount().then((n) => live && setFresh(n), () => {});
    return () => {
      live = false;
    };
  }, [userId]);

  if (isPending) return <span className="h-10 w-10 rounded-full bg-subtle" aria-hidden="true" />;

  if (!data) {
    return (
      <Link
        href="/signin"
        onClick={(e) => {
          // Come back to this page after signing in (read at click time: no URL hooks in the shell).
          const here = window.location.pathname + window.location.search;
          if (here !== "/") {
            e.preventDefault();
            router.push(`/signin?next=${encodeURIComponent(here)}`);
          }
        }}
        className="inline-flex h-10 shrink-0 items-center whitespace-nowrap rounded-full bg-fg px-4 text-[13px] font-semibold text-bg hover:opacity-90"
      >
        Sign in
      </Link>
    );
  }

  const { name, email, image } = data.user;
  const initial = (name || email).trim().charAt(0).toUpperCase();
  return (
    <details ref={ref} className="relative">
      <summary
        aria-label={`Account: ${name || email}${fresh ? `, ${fresh} new roles in your alerts` : ""}`}
        className="relative flex h-10 w-10 cursor-pointer list-none items-center justify-center rounded-full bg-accent text-sm font-semibold text-accent-fg [&::-webkit-details-marker]:hidden"
      >
        {/* eslint-disable-next-line @next/next/no-img-element -- tiny avatar from Google */}
        {image ? <img src={image} alt="" className="h-full w-full rounded-full object-cover" referrerPolicy="no-referrer" /> : initial}
        {fresh > 0 && (
          <span aria-hidden="true" className="absolute -right-0.5 -top-0.5 h-3 w-3 rounded-full border-2 border-bg bg-danger" />
        )}
      </summary>
      <div className="absolute right-0 z-40 mt-2 w-64 rounded-xl border border-border bg-surface p-1.5 shadow-[0_16px_40px_-20px_rgba(0,0,0,0.35)]">
        <div className="px-3 py-2">
          <p className="truncate text-sm font-semibold">{name || "Your account"}</p>
          <p className="truncate text-xs text-muted">{email}</p>
        </div>
        <div className="my-1 h-px bg-border" />
        <Link href="/alerts" onClick={() => ref.current && (ref.current.open = false)} className="flex items-center justify-between rounded-lg px-3 py-2 text-sm hover:bg-subtle">
          Alerts
          {fresh > 0 && <span className="rounded-full bg-accent px-2 py-px text-[11px] font-semibold text-accent-fg">{fresh > 99 ? "99+" : fresh} new</span>}
        </Link>
        <Link href="/saved" onClick={() => ref.current && (ref.current.open = false)} className="block rounded-lg px-3 py-2 text-sm hover:bg-subtle">
          My jobs
        </Link>
        <Link href="/pricing" onClick={() => ref.current && (ref.current.open = false)} className="block rounded-lg px-3 py-2 text-sm hover:bg-subtle">
          Pricing
        </Link>
        <Link href="/account" onClick={() => ref.current && (ref.current.open = false)} className="block rounded-lg px-3 py-2 text-sm hover:bg-subtle">
          Account
        </Link>
        <button
          type="button"
          onClick={async () => {
            await authClient.signOut();
            if (ref.current) ref.current.open = false;
            router.refresh();
          }}
          className="block w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-subtle"
        >
          Sign out
        </button>
      </div>
    </details>
  );
}
