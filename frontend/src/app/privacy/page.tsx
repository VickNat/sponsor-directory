import type { Metadata } from "next";
import Link from "next/link";

import { LegalPage } from "@/components/LegalPage";
import { CONTACT_EMAIL, OPERATOR, OPERATOR_PLACE } from "@/lib/legal";

export const metadata: Metadata = {
  title: "Privacy",
  description: "What Landfall stores about you, who processes it, and how to delete it.",
  alternates: { canonical: "/privacy" },
};

export default function PrivacyPage() {
  return (
    <LegalPage
      eyebrow="Privacy"
      title="What we keep about you"
      intro={<>As little as possible. We don’t sell your data or show you ads based on it.</>}
      sections={[
        {
          title: "Who is responsible",
          body: (
            <p>
              Landfall is run by {OPERATOR}, {OPERATOR_PLACE}. Contact us about your data at{" "}
              <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>.
            </p>
          ),
        },
        {
          title: "Without an account",
          body: (
            <p>
              Nothing that identifies you. Your browser keeps a few small settings: your “Working in” country, your light/dark
              choice, your last jobs search, and when you last visited the jobs page (to mark new roles). They stay in your
              browser. To show prices for where you are, the pricing page reads the country your connection comes from; we don’t
              store it.
            </p>
          ),
        },
        {
          title: "With an account",
          body: (
            <p>
              Your name, email address and, if you sign in with Google, your profile picture, plus what you save on Landfall: roles,
              notes, alerts, companies you watch and API keys (we keep only a fingerprint of each key). We use this only to run your
              account, show you what you saved and send the alert emails you set up.
            </p>
          ),
        },
        {
          title: "Payments",
          body: (
            <p>
              Pro passes are sold by our reseller Paddle (Paddle.com), the Merchant of Record for our orders. Paddle collects your
              payment details, name, email and country under{" "}
              <a href="https://www.paddle.com/legal/privacy" target="_blank" rel="noopener">its own privacy policy</a>. We receive
              confirmation of what you bought, your email and your country. We never see your card details.
            </p>
          ),
        },
        {
          title: "Services that process data for us",
          body: (
            <ul className="list-disc space-y-1.5 pl-5">
              <li>Vercel: hosts the site.</li>
              <li>Neon: stores accounts and saved items in its database.</li>
              <li>Google: sign-in, if you choose “Continue with Google”.</li>
              <li>Resend: sends sign-in links and alert emails.</li>
              <li>Paddle: payments for Pro.</li>
            </ul>
          ),
        },
        {
          title: "Emails",
          body: (
            <p>
              We email you only for sign-in links and the job alerts you create. Every alert email has a link to stop that alert’s
              emails, and you can change or delete alerts any time.
            </p>
          ),
        },
        {
          title: "Partner links",
          body: (
            <p>
              Links marked “Partner” go through a /go/ address on this site so we can count clicks. We keep only a daily total per
              partner, nothing about who clicked. What the partner’s site does next is covered by its own privacy policy.
            </p>
          ),
        },
        {
          title: "Deleting your data",
          body: (
            <p>
              Delete your account any time from your account page; everything saved in it is deleted with it. To ask what we hold
              about you, or anything else about your data, email <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>.
            </p>
          ),
        },
        {
          title: "The data we show",
          body: (
            <p>
              Landfall lists public data from official registers and companies’ own job boards. See{" "}
              <Link href="/about">about the data</Link>.
            </p>
          ),
        },
      ]}
    />
  );
}
