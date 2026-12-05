import type { Metadata } from "next";

import { LegalPage } from "@/components/LegalPage";
import { CONTACT_EMAIL } from "@/lib/legal";

export const metadata: Metadata = {
  title: "Refund Policy",
  description: "Full refunds on Pro passes within 14 days of purchase.",
  alternates: { canonical: "/refunds" },
};

export default function RefundsPage() {
  return (
    <LegalPage
      eyebrow="Refunds"
      title="Refund Policy"
      intro={<>If Pro isn’t right for you, you can get your money back.</>}
      sections={[
        {
          title: "14-day refunds",
          body: <p>You can ask for a full refund of a Pro pass within 14 days of buying it, for any reason.</p>,
        },
        {
          title: "How to ask",
          body: (
            <>
              <p>
                Email <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a> from the address you bought with, or use the link in
                your Paddle receipt, or contact Paddle at <a href="https://paddle.net" target="_blank" rel="noopener">paddle.net</a>.
              </p>
              <p>
                Our order process is conducted by our online reseller Paddle.com, the Merchant of Record for all our orders, so Paddle
                issues the refund to your original payment method. Your bank may take a few days to show it.
              </p>
            </>
          ),
        },
        {
          title: "After a refund",
          body: <p>Your Pro pass ends and your account returns to Free. Everything you saved stays.</p>,
        },
      ]}
    />
  );
}
