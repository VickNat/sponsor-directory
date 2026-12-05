"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { authClient } from "@/lib/auth-client";

export function SignOutButton() {
  const router = useRouter();
  return (
    <button
      type="button"
      onClick={async () => {
        await authClient.signOut();
        router.push("/");
        router.refresh();
      }}
      className="inline-flex h-11 items-center rounded-[10px] border border-border-strong bg-surface px-5 font-semibold hover:border-fg/40"
    >
      Sign out
    </button>
  );
}

/** Two-step delete: nothing is removed until the second click. */
export function DeleteAccountButton() {
  const router = useRouter();
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState("");
  if (!confirming) {
    return (
      <button type="button" onClick={() => setConfirming(true)} className="text-sm font-semibold text-danger hover:underline">
        Delete my account
      </button>
    );
  }
  return (
    <div className="rounded-xl border border-danger/40 p-4">
      <p className="text-sm">This permanently deletes your account and everything saved in it. It can’t be undone.</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={async () => {
            const { error: err } = await authClient.deleteUser();
            if (err) setError(err.message ?? "Couldn’t delete the account. Try again.");
            else {
              router.push("/");
              router.refresh();
            }
          }}
          className="inline-flex h-10 items-center rounded-[10px] bg-danger px-4 text-sm font-semibold text-white hover:opacity-90"
        >
          Delete permanently
        </button>
        <button type="button" onClick={() => setConfirming(false)} className="inline-flex h-10 items-center rounded-[10px] border border-border-strong px-4 text-sm font-semibold">
          Keep my account
        </button>
      </div>
      {error && <p className="mt-2 text-[13px] text-danger">{error}</p>}
    </div>
  );
}
