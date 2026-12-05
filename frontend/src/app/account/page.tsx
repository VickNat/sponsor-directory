import type { Metadata } from "next";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { DeleteAccountButton, SignOutButton } from "@/components/AccountActions";
import { authConfigured } from "@/lib/auth-config";
import { formatDate } from "@/lib/format";

export const metadata: Metadata = { title: "Your account", robots: { index: false } };

export default function AccountPage() {
  return (
    <div className="mx-auto max-w-[640px] px-4 pb-10 pt-14 sm:px-6 sm:pt-20">
      <Suspense fallback={<div className="h-48 animate-pulse rounded-2xl bg-subtle" aria-hidden="true" />}>
        <Account />
      </Suspense>
    </div>
  );
}

async function Account() {
  if (!authConfigured) redirect("/signin");
  const { auth } = await import("@/lib/auth");
  const session = await auth.api.getSession({ headers: await headers() });
  if (!session) redirect("/signin?next=/account");
  const { name, email, createdAt } = session.user;
  return (
    <>
      <h1 className="font-serif text-[2.4rem] font-normal leading-tight tracking-[-0.02em]">Your account</h1>
      <dl className="mt-8 divide-y divide-border rounded-2xl border border-border bg-surface">
        {[
          ["Name", name || "Not set"],
          ["Email", email],
          ["Member since", formatDate(new Date(createdAt).toISOString())],
        ].map(([k, v]) => (
          <div key={k} className="flex flex-wrap justify-between gap-2 px-5 py-4 text-sm">
            <dt className="text-muted">{k}</dt>
            <dd className="font-medium">{v}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-6">
        <SignOutButton />
      </div>
      <section aria-labelledby="danger-h" className="mt-14 border-t border-border pt-6">
        <h2 id="danger-h" className="eyebrow text-muted">Delete account</h2>
        <div className="mt-3">
          <DeleteAccountButton />
        </div>
      </section>
    </>
  );
}
