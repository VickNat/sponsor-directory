import type { Metadata } from "next";
import { headers } from "next/headers";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import type { ApiKeyInfo } from "@/app/actions/me";
import { DeleteAccountButton, SignOutButton } from "@/components/AccountActions";
import { ApiKeys } from "@/components/ApiKeys";
import { API_URL } from "@/lib/api";

// The address API-key users call (api.landfall.works once set); the site itself may use another.
const PUBLIC_API_URL = (process.env.PUBLIC_API_URL || API_URL).replace(/\/$/, "");
import { authConfigured } from "@/lib/auth-config";
import { formatDate } from "@/lib/format";
import { FREE, type MyPlan } from "@/lib/plan";
import { userApi } from "@/lib/viewer";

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
  const viewer = { token: session.session.token, user: session.user };
  const [keys, plan] = await Promise.all([
    userApi<ApiKeyInfo[]>(viewer, "GET", "/me/api-keys").catch((): ApiKeyInfo[] => []),
    userApi<MyPlan>(viewer, "GET", "/me/plan").catch(() => null),
  ]);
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
      <section aria-labelledby="plan-h" className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-surface px-5 py-4">
        <div>
          <h2 id="plan-h" className="text-sm text-muted">Plan</h2>
          <p className="mt-0.5 font-semibold">
            {plan?.plan === "pro"
              ? `Pro${plan.period_end ? ` until ${formatDate(plan.period_end)}` : ""}`
              : "Free"}
          </p>
        </div>
        <Link href="/pricing" className="text-sm font-semibold text-accent hover:underline">
          {plan?.plan === "pro" ? "What Pro includes" : "See Pro"}
        </Link>
      </section>
      <div className="mt-6">
        <SignOutButton />
      </div>
      <section aria-labelledby="api-h" className="mt-14 border-t border-border pt-6">
        <h2 id="api-h" className="eyebrow text-muted">API keys</h2>
        <div className="mt-3">
          <ApiKeys keys={keys} apiBase={PUBLIC_API_URL} perDay={plan?.limits.api_per_day ?? FREE.api_per_day} />
        </div>
      </section>
      <section aria-labelledby="danger-h" className="mt-14 border-t border-border pt-6">
        <h2 id="danger-h" className="eyebrow text-muted">Delete account</h2>
        <div className="mt-3">
          <DeleteAccountButton />
        </div>
      </section>
    </>
  );
}
