import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-2xl px-4 py-24 text-center sm:px-6 sm:py-32">
      <p className="text-xs font-medium uppercase tracking-[0.16em] text-accent">Not found</p>
      <h1 className="mt-4 font-serif text-5xl leading-[1.05] tracking-tight text-fg sm:text-6xl">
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
