"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { type ApiKeyInfo, createApiKey, revokeApiKey } from "@/app/actions/me";

const fmt = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

/** Personal API keys: make one (shown once), see when each was last used, revoke. */
export function ApiKeys({ keys, apiBase, perDay }: { keys: ApiKeyInfo[]; apiBase: string; perDay: number }) {
  const router = useRouter();
  const [name, setName] = useState("");
  const [fresh, setFresh] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  const [pending, start] = useTransition();

  return (
    <div className="space-y-4">
      <p className="text-sm leading-relaxed text-fg-soft">
        Read the directory and jobs from your own code: up to {perDay.toLocaleString("en-GB")} requests a day and 60 a minute per key.
        Send the key in an <code className="font-mono text-[13px]">X-API-Key</code> header.{" "}
        <a href={`${apiBase}/docs`} target="_blank" rel="noopener" className="font-semibold text-accent hover:underline">API reference</a>
      </p>

      {fresh && (
        <div className="rounded-xl border border-accent bg-accent-soft p-4">
          <p className="text-sm font-semibold text-accent">Copy your key now. We only keep a fingerprint of it, so it won’t be shown again.</p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <code className="min-w-0 flex-1 break-all rounded-lg bg-surface px-3 py-2 font-mono text-[13px]">{fresh}</code>
            <button
              type="button"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(fresh);
                  setCopied(true);
                } catch {
                  /* select it by hand */
                }
              }}
              className="h-9 rounded-[10px] bg-fg px-4 text-[13px] font-semibold text-bg"
            >
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
          <pre className="mt-3 overflow-x-auto rounded-lg bg-surface px-3 py-2 font-mono text-[12px] text-fg-soft">{`curl -H "X-API-Key: ${fresh.slice(0, 8)}…" "${apiBase}/jobs?country=GB&sponsorship=offered"`}</pre>
        </div>
      )}

      {keys.length > 0 && (
        <ul className="divide-y divide-border rounded-xl border border-border bg-surface">
          {keys.map((k) => (
            <li key={k.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3 text-sm">
              <span className="font-semibold">{k.name}</span>
              <code className="font-mono text-[13px] text-muted">{k.prefix}…</code>
              <span className="flex-1 text-xs text-muted">
                Made {fmt(k.created_at)} · {k.last_used_at ? `last used ${fmt(k.last_used_at)}` : "never used"}
              </span>
              <button
                type="button"
                disabled={pending}
                onClick={() =>
                  start(async () => {
                    await revokeApiKey(k.id);
                    router.refresh();
                  })
                }
                className="text-[13px] font-medium text-muted hover:text-danger disabled:opacity-60"
              >
                Revoke
              </button>
            </li>
          ))}
        </ul>
      )}

      <form
        className="flex flex-wrap gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setError("");
          start(async () => {
            const r = await createApiKey(name.trim() || "My key");
            if (!r.ok) return setError(r.error ?? "Couldn’t make a key.");
            setFresh(r.data!.key);
            setCopied(false);
            setName("");
            router.refresh();
          });
        }}
      >
        <label htmlFor="key-name" className="sr-only">Key name</label>
        <input
          id="key-name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={64}
          placeholder="Name, e.g. job tracker script"
          className="h-10 min-w-0 flex-[1_1_220px] rounded-[10px] border border-border-strong bg-surface px-3 text-sm"
        />
        <button type="submit" disabled={pending} className="h-10 rounded-[10px] border border-border-strong px-4 text-sm font-semibold hover:border-fg/40 disabled:opacity-60">
          Create key
        </button>
        {error && <p className="w-full text-xs text-danger">{error}</p>}
      </form>
    </div>
  );
}
