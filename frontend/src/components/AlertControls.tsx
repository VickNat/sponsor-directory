"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { deleteAlert, markSeen, updateAlert } from "@/app/actions/me";
import type { Alert } from "@/lib/api";

/** A link that first marks its group's new roles as seen ("See the 4 new roles"). */
export function SeenLink({ href, what, className, children }: {
  href: string; what: { alert_id?: number; company_id?: number }; className?: string; children: React.ReactNode;
}) {
  const router = useRouter();
  const [pending, start] = useTransition();
  return (
    <a
      href={href}
      aria-disabled={pending}
      onClick={(e) => {
        e.preventDefault();
        start(async () => {
          await markSeen(what);
          router.push(href);
        });
      }}
      className={className}
    >
      {children}
    </a>
  );
}

export function MarkAllSeen() {
  const router = useRouter();
  const [pending, start] = useTransition();
  return (
    <button
      type="button"
      disabled={pending}
      onClick={() =>
        start(async () => {
          await markSeen();
          router.refresh();
        })
      }
      className="h-9 rounded-full border border-border-strong px-4 text-[13px] font-semibold hover:border-fg/40 disabled:opacity-60"
    >
      Mark all as seen
    </button>
  );
}

const EMAIL_LABEL: Record<Alert["email"], string> = { daily: "Daily email", weekly: "Weekly email", off: "No email" };

/** Email frequency (shown once email is switched on), the private RSS feed, and delete. */
export function AlertSettings({ alert, emailEnabled, feedUrl, dailyAllowed }: {
  alert: Alert; emailEnabled: boolean; feedUrl: string; dailyAllowed: boolean;
}) {
  const router = useRouter();
  const [email, setEmail] = useState(alert.email);
  const [copied, setCopied] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [pending, start] = useTransition();
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px] font-medium text-muted">
      {emailEnabled && (
        <select
          aria-label={`Email for ${alert.label}`}
          value={email}
          disabled={pending}
          onChange={(e) => {
            const next = e.target.value as Alert["email"];
            setEmail(next);
            start(async () => {
              await updateAlert(alert.id, { email: next });
            });
          }}
          className="h-8 rounded-[8px] border border-border-strong bg-surface px-2 text-[13px] text-fg"
        >
          {(Object.keys(EMAIL_LABEL) as Alert["email"][]).map((k) => (
            <option key={k} value={k} disabled={k === "daily" && !dailyAllowed && email !== "daily"}>
              {EMAIL_LABEL[k]}{k === "daily" && !dailyAllowed ? " (Pro)" : ""}
            </option>
          ))}
        </select>
      )}
      <button
        type="button"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(feedUrl);
            setCopied(true);
            setTimeout(() => setCopied(false), 2000);
          } catch {
            window.prompt("Your private RSS feed for this alert:", feedUrl);
          }
        }}
        title="A private feed for your RSS reader. Anyone with the link can read it."
        className="hover:text-fg"
      >
        {copied ? "Feed link copied" : "Copy RSS feed"}
      </button>
      {confirm ? (
        <span className="inline-flex items-center gap-2">
          <button
            type="button"
            disabled={pending}
            onClick={() =>
              start(async () => {
                await deleteAlert(alert.id);
                router.refresh();
              })
            }
            className="font-semibold text-danger disabled:opacity-60"
          >
            Delete alert
          </button>
          <button type="button" onClick={() => setConfirm(false)} className="hover:text-fg">Keep</button>
        </span>
      ) : (
        <button type="button" onClick={() => setConfirm(true)} className="hover:text-danger">Delete</button>
      )}
    </div>
  );
}
