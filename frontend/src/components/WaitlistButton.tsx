"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { setWaitlist } from "@/app/actions/me";

/** "Tell me when Pro launches": signed in, a toggle; signed out, sign in first. */
export function WaitlistButton({ onList, signedIn, country }: { onList: boolean; signedIn: boolean; country: string }) {
  const router = useRouter();
  const [on, setOn] = useState(onList);
  const [pending, start] = useTransition();
  if (!signedIn) {
    return (
      <a href="/signin?next=/pricing" className="inline-flex h-12 w-full items-center justify-center rounded-[10px] bg-accent px-5 font-semibold text-accent-fg hover:opacity-90">
        Sign in to hear when Pro launches
      </a>
    );
  }
  return (
    <div>
      <button
        type="button"
        disabled={pending}
        aria-pressed={on}
        onClick={() =>
          start(async () => {
            const r = await setWaitlist(!on, country);
            if (r.ok) {
              setOn(!on);
              router.refresh();
            }
          })
        }
        className={`inline-flex h-12 w-full items-center justify-center rounded-[10px] px-5 font-semibold disabled:opacity-60 ${on ? "border border-accent bg-accent-soft text-accent" : "bg-accent text-accent-fg hover:opacity-90"}`}
      >
        {on ? "You’re on the list" : "Tell me when Pro launches"}
      </button>
      {on && <p className="mt-2 text-center text-xs text-muted">We’ll let you know once. Press again to leave the list.</p>}
    </div>
  );
}
