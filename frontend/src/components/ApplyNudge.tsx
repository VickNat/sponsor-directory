"use client";

import Link from "next/link";
import { useEffect, useState, useTransition } from "react";

import { saveJob, updateSaved } from "@/app/actions/me";
import { authClient } from "@/lib/auth-client";

type Pending = { id: number; title: string; company: string; at: number };
const KEY = "landfall_apply";
const AWAY_MS = 15_000; // back after this long: they probably looked at (or sent) the application

/** "Did you apply?": after an Apply click and a return to the tab, offer to track it as Applied
 * in one tap (the moment people forget to). Mounted once in the layout. */
export function ApplyNudge() {
  return process.env.NEXT_PUBLIC_AUTH_ENABLED === "1" ? <Nudge /> : null;
}

function read(): Pending | null {
  try {
    return JSON.parse(sessionStorage.getItem(KEY) ?? "null");
  } catch {
    return null;
  }
}

function forget() {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    /* storage blocked */
  }
}

function Nudge() {
  const { data } = authClient.useSession();
  const [ask, setAsk] = useState<Pending | null>(null);
  const [done, setDone] = useState("");
  const [pending, start] = useTransition();

  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      const a = (e.target as Element | null)?.closest?.("a[data-apply-job]") as HTMLAnchorElement | null;
      if (!a) return;
      const p: Pending = { id: Number(a.dataset.applyJob), title: a.dataset.applyTitle ?? "", company: a.dataset.applyCompany ?? "", at: Date.now() };
      try {
        sessionStorage.setItem(KEY, JSON.stringify(p));
      } catch {
        /* storage blocked: no nudge */
      }
    };
    const onBack = () => {
      if (document.visibilityState !== "visible") return;
      const p = read();
      if (p && Date.now() - p.at > AWAY_MS) {
        forget();
        setDone("");
        setAsk(p);
      }
    };
    document.addEventListener("click", onClick, true);
    document.addEventListener("visibilitychange", onBack);
    return () => {
      document.removeEventListener("click", onClick, true);
      document.removeEventListener("visibilitychange", onBack);
    };
  }, []);

  if (!ask) return null;
  const track = () =>
    start(async () => {
      const r = await saveJob(ask.id);
      if (r.ok && r.data) {
        await updateSaved(r.data.id, { status: "applied" });
        setDone("Tracked as Applied.");
        setTimeout(() => setAsk(null), 2500);
      } else setDone("Couldn’t save it. Try from the role’s Save button.");
    });

  return (
    <div role="dialog" aria-label="Did you apply?" className="fixed inset-x-4 bottom-4 z-50 mx-auto max-w-md rounded-2xl border border-border bg-surface p-4 shadow-[0_20px_50px_-20px_rgba(0,0,0,0.45)] sm:inset-x-auto sm:right-6">
      {done ? (
        <p className="text-sm font-semibold text-accent">
          {done} <Link href="/saved" className="font-medium text-muted underline underline-offset-2">My jobs</Link>
        </p>
      ) : (
        <>
          <p className="text-sm">
            Did you apply to <strong>{ask.title}</strong>{ask.company ? <> at {ask.company}</> : null}?
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            {data ? (
              <button type="button" disabled={pending} onClick={track} className="h-9 rounded-[10px] bg-accent px-4 text-[13px] font-semibold text-accent-fg disabled:opacity-60">
                Yes, track it
              </button>
            ) : (
              <Link href="/signin?next=/saved" className="inline-flex h-9 items-center rounded-[10px] bg-accent px-4 text-[13px] font-semibold text-accent-fg">
                Sign in to track it
              </Link>
            )}
            <button type="button" onClick={() => setAsk(null)} className="h-9 px-3 text-[13px] font-medium text-muted hover:text-fg">
              Not yet
            </button>
          </div>
        </>
      )}
    </div>
  );
}
