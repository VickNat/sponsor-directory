"use client";

import { useState } from "react";

import { authClient } from "@/lib/auth-client";

/** Google sign-in, plus email links where they're available. `next` is where to land after. */
export function SignInForm({ next, google, email }: { next: string; google: boolean; email: boolean }) {
  const [address, setAddress] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [error, setError] = useState("");

  async function sendLink(e: React.FormEvent) {
    e.preventDefault();
    if (!/^\S+@\S+\.\S+$/.test(address)) {
      setState("error");
      setError("Enter an email address like name@example.com.");
      return;
    }
    setState("sending");
    const { error: err } = await authClient.signIn.magicLink({ email: address, callbackURL: next });
    if (err) {
      setState("error");
      setError(err.message ?? "Couldn’t send the link. Try again.");
    } else setState("sent");
  }

  if (!google && !email) {
    return (
      <p className="rounded-xl border border-dashed border-border-strong px-5 py-4 text-sm text-muted">
        Sign-in isn’t switched on yet. Everything on Landfall works without an account.
      </p>
    );
  }

  return (
    <div className="space-y-5">
      {google && (
        <button
          type="button"
          onClick={() => authClient.signIn.social({ provider: "google", callbackURL: next })}
          className="flex h-12 w-full items-center justify-center gap-3 rounded-[10px] border border-border-strong bg-surface font-semibold text-fg hover:border-fg/40"
        >
          <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
            <path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9 3.6l6.7-6.7C35.6 2.4 30.2 0 24 0 14.6 0 6.6 5.4 2.6 13.2l7.8 6.1C12.3 13.6 17.7 9.5 24 9.5z" />
            <path fill="#4285F4" d="M46.5 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.7c-.6 3-2.3 5.5-4.8 7.2l7.5 5.8c4.4-4.1 7.1-10.1 7.1-17.5z" />
            <path fill="#FBBC05" d="M10.4 28.7c-.5-1.4-.8-3-.8-4.7s.3-3.2.8-4.7l-7.8-6.1C.9 16.5 0 20.1 0 24s.9 7.5 2.6 10.8l7.8-6.1z" />
            <path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.5-5.8c-2.1 1.4-4.8 2.3-8.4 2.3-6.3 0-11.7-4.1-13.6-9.8l-7.8 6.1C6.6 42.6 14.6 48 24 48z" />
          </svg>
          Continue with Google
        </button>
      )}
      {google && email && (
        <p className="flex items-center gap-3 text-xs text-muted">
          <span className="h-px flex-1 bg-border" /> or <span className="h-px flex-1 bg-border" />
        </p>
      )}
      {email &&
        (state === "sent" ? (
          <p role="status" className="rounded-xl bg-accent-soft px-5 py-4 text-sm text-fg">
            Check your inbox for a sign-in link. It expires in 5 minutes.
          </p>
        ) : (
          <form onSubmit={sendLink} noValidate className="space-y-2.5">
            <label htmlFor="signin-email" className="text-sm font-semibold">
              Email
            </label>
            <input
              id="signin-email"
              type="email"
              autoComplete="email"
              value={address}
              onChange={(e) => {
                setAddress(e.target.value);
                if (state === "error") setState("idle");
              }}
              placeholder="name@example.com"
              aria-invalid={state === "error"}
              aria-describedby={state === "error" ? "signin-error" : undefined}
              className="h-12 w-full rounded-[10px] border border-border-strong bg-surface px-4 text-base outline-none focus:border-fg/50"
            />
            {state === "error" && (
              <p id="signin-error" className="text-[13px] text-danger">
                {error}
              </p>
            )}
            <button
              type="submit"
              disabled={state === "sending"}
              className="h-12 w-full rounded-[10px] bg-accent font-semibold text-accent-fg hover:opacity-90"
            >
              {state === "sending" ? "Sending…" : "Email me a sign-in link"}
            </button>
          </form>
        ))}
    </div>
  );
}
