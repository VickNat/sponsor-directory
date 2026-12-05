import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { SignInForm } from "@/components/SignInForm";
import { authConfigured, emailLinksEnabled, googleEnabled } from "@/lib/auth-config";

export const metadata: Metadata = { title: "Sign in", robots: { index: false } };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/** Only same-site paths, so a crafted link can't bounce people elsewhere after signing in. */
function safeNext(v: string | string[] | undefined): string {
  const s = Array.isArray(v) ? v[0] : v;
  return s && s.startsWith("/") && !s.startsWith("//") && !s.startsWith("/\\") ? s : "/";
}

export default function SignInPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <div className="mx-auto max-w-[420px] px-4 pb-10 pt-16 sm:pt-24">
      <h1 className="font-serif text-[2.4rem] font-normal leading-tight tracking-[-0.02em]">Sign in to Landfall</h1>
      <p className="mt-3 text-muted">Save roles, track your applications and get alerts for new ones.</p>
      <div className="mt-8">
        <Suspense fallback={<div className="h-12 animate-pulse rounded-[10px] bg-subtle" aria-hidden="true" />}>
          {searchParams.then((sp) => (
            <SignInForm next={safeNext(sp.next)} google={authConfigured && googleEnabled} email={authConfigured && emailLinksEnabled} />
          ))}
        </Suspense>
      </div>
      <p className="mt-8 text-xs leading-relaxed text-muted">
        We only use your name and email to run your account. See <Link href="/privacy" className="underline underline-offset-2 hover:text-fg">privacy</Link>.
      </p>
    </div>
  );
}
