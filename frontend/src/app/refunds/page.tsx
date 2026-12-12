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
                Email <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a> from the address you bought with, or reply to your
                Dodo Payments receipt.
              </p>
              <p>
                Our order process is conducted by our online reseller <a href="https://dodopayments.com" target="_blank" rel="noopener">Dodo Payments</a>, the Merchant of Record for all
                our orders, so Dodo Payments issues the refund to your original payment method. Your bank may take a few days to show it.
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
