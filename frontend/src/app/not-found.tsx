import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-2xl px-4 py-24 text-center sm:px-6 sm:py-32">
      <p className="eyebrow text-accent">Not found</p>
      <h1 className="mt-3 font-serif text-[2.6rem] font-normal leading-[1.04] tracking-[-0.02em] text-fg sm:text-6xl">
        No company here.
      </h1>
      <p className="mx-auto mt-5 max-w-md leading-relaxed text-muted">
        It may have been merged into another company, or the link is mistyped. Search the directory instead.
      </p>
      <Link
        href="/"
        className="mt-8 inline-flex h-11 items-center gap-2 rounded-full bg-fg px-6 text-sm font-medium text-bg transition-opacity hover:opacity-90"
      >
        Search companies <span aria-hidden="true">→</span>
      </Link>
    </div>
  );
}
