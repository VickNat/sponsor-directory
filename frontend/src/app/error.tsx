"use client"; // Error boundaries must be Client Components

import Link from "next/link";
import { useEffect } from "react";

/** Unexpected errors anywhere in a page: say so plainly and offer a retry. */
export default function Error({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div className="mx-auto max-w-2xl px-4 py-24 text-center sm:px-6 sm:py-32">
      <p className="text-xs font-medium uppercase tracking-[0.16em] text-danger">Something went wrong</p>
      <h1 className="mt-4 font-serif text-5xl leading-[1.05] tracking-tight text-fg sm:text-6xl">
        This page didn’t load.
      </h1>
      <p className="mx-auto mt-5 max-w-md leading-relaxed text-muted">
        The directory may be waking up or briefly unavailable. Try again in a moment.
      </p>
      <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
        <button
          type="button"
          onClick={() => retry()}
          className="inline-flex h-11 items-center rounded-full bg-fg px-6 text-sm font-medium text-bg transition-opacity hover:opacity-90"
        >
          Try again
        </button>
        <Link
          href="/"
          className="inline-flex h-11 items-center rounded-full border border-border bg-surface px-6 text-sm font-medium text-fg hover:border-fg/40"
        >
          Home
        </Link>
      </div>
    </div>
  );
}
