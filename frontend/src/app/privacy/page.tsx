import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Privacy",
  description: "What Landfall stores about you, and how to delete it.",
  alternates: { canonical: "/privacy" },
};

const ITEMS: [string, string][] = [
  ["Without an account", "Nothing about you. Your “Working in” country and light/dark choice are kept in your own browser (a cookie and local storage) and never sent anywhere else."],
  ["With an account", "Your name, email address and profile picture from Google (or your email, if you sign in with a link), plus what you save on Landfall. We use them only to run your account."],
  ["Sharing", "We don’t sell or share your data. Accounts are stored with our database provider (Neon) and the site runs on Vercel."],
  ["Partner links", "Links marked “Partner” go through a /go/ address on this site so we can count clicks. We keep only a daily total per partner, nothing about who clicked. What the partner’s site does next is covered by its own privacy policy."],
  ["Deleting", "Delete your account any time from your account page. Everything saved in it is deleted with it."],
];

export default function PrivacyPage() {
  return (
    <article className="mx-auto max-w-[720px] px-4 pb-10 pt-14 sm:px-6 sm:pt-20">
      <p className="eyebrow text-accent">Privacy</p>
      <h1 className="mt-3 font-serif text-[2.6rem] font-normal leading-[1.04] tracking-[-0.02em] sm:text-6xl">What we keep about you</h1>
      <p className="mt-5 text-lg text-muted">As little as possible.</p>
      <dl className="mt-10 space-y-7">
        {ITEMS.map(([k, v]) => (
          <div key={k}>
            <dt className="font-serif text-2xl">{k}</dt>
            <dd className="mt-2 leading-relaxed text-fg-soft">{v}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-12 text-sm text-muted">
        Landfall lists public data from official registers and companies’ own job boards. See <Link href="/about" className="underline underline-offset-2 hover:text-fg">about the data</Link>.
      </p>
    </article>
  );
}
