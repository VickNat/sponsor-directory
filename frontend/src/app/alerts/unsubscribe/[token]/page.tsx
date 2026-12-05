import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { unsubscribeAlert } from "@/lib/unsubscribe";

export const metadata: Metadata = { title: "Stop alert emails", robots: { index: false } };

type Props = { params: Promise<{ token: string }>; searchParams: Promise<{ done?: string }> };

/** The "Stop these emails" link. A button, not a GET that unsubscribes: link scanners in mail
 * systems open every link, and shouldn't turn alerts off. */
export default function UnsubscribePage(props: Props) {
  return (
    <Suspense fallback={<div className="mx-auto mt-20 h-40 max-w-[520px] animate-pulse rounded-2xl bg-subtle" aria-hidden="true" />}>
      <Unsubscribe {...props} />
    </Suspense>
  );
}

async function Unsubscribe({ params, searchParams }: Props) {
  const { token } = await params;
  const { done } = await searchParams;
  async function stop() {
    "use server";
    const ok = await unsubscribeAlert(token);
    const { redirect } = await import("next/navigation");
    redirect(`/alerts/unsubscribe/${encodeURIComponent(token)}?done=${ok ? "1" : "0"}`);
  }
  return (
    <div className="mx-auto max-w-[520px] px-4 pb-16 pt-20 text-center sm:px-6">
      <h1 className="font-serif text-[2.2rem] font-normal leading-tight tracking-[-0.02em]">
        {done === "1" ? "Emails stopped" : done === "0" ? "Link not found" : "Stop emails for this alert?"}
      </h1>
      <p className="mt-3 text-[15px] text-muted">
        {done === "1"
          ? "You won’t get emails for this alert any more. It still shows new roles on your Alerts page."
          : done === "0"
            ? "This alert may have been deleted already."
            : "You’ll stop getting emails for this one alert. Your other alerts don’t change."}
      </p>
      {done ? (
        <Link href="/alerts" className="mt-7 inline-flex h-11 items-center rounded-full bg-fg px-6 text-sm font-semibold text-bg hover:opacity-90">
          Manage alerts
        </Link>
      ) : (
        <form action={stop} className="mt-7">
          <button type="submit" className="h-11 rounded-full bg-fg px-6 text-sm font-semibold text-bg hover:opacity-90">
            Stop these emails
          </button>
        </form>
      )}
    </div>
  );
}
