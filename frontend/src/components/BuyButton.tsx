"use client";

import { useState, useTransition } from "react";

import { startCheckout } from "@/app/actions/me";

/** "Buy": opens Dodo's checkout for one pass (or sends a signed-out visitor to sign in first). */
export function BuyButton({ pass, signedIn, label }: { pass: "month" | "quarter"; signedIn: boolean; label: string }) {
  const [error, setError] = useState("");
  const [pending, start] = useTransition();
  if (!signedIn) {
    return (
      <a href="/signin?next=/pricing" className="mt-3 inline-flex h-10 w-full items-center justify-center rounded-[10px] bg-accent px-4 text-sm font-semibold text-accent-fg hover:opacity-90">
        Sign in to buy
      </a>
    );
  }
  return (
    <div className="mt-3">
      <button
        type="button"
        disabled={pending}
        onClick={() =>
          start(async () => {
            setError("");
            const r = await startCheckout(pass);
            if (r.ok && r.data) window.location.assign(r.data.url);
            else setError(r.ok ? "Couldn’t open the payment page." : (r.error ?? "Sign in again, then try once more."));
          })
        }
        className="inline-flex h-10 w-full items-center justify-center rounded-[10px] bg-accent px-4 text-sm font-semibold text-accent-fg hover:opacity-90 disabled:opacity-60"
      >
        {pending ? "Opening checkout…" : label}
      </button>
      {error && <p className="mt-1.5 text-xs text-danger">{error}</p>}
    </div>
  );
}
