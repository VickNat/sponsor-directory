import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-6xl px-4 pb-16 pt-8 sm:px-6">
      <div className="rounded-lg border border-dashed border-border px-6 py-14 text-center">
        <p className="font-medium text-fg">We couldn’t find that company.</p>
        <p className="mt-1 text-sm text-muted">
          It may have been merged into another company, or the link is mistyped.
        </p>
        <Link href="/" className="mt-4 inline-block text-sm font-medium text-accent underline-offset-4 hover:underline">
          Search the directory
        </Link>
      </div>
    </div>
  );
}
