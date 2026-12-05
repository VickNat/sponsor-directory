import type { Metadata } from "next";
import Link from "next/link";

import { LegalPage } from "@/components/LegalPage";
import { CONTACT_EMAIL, OPERATOR, OPERATOR_PLACE } from "@/lib/legal";
import { PARTNERS_ENABLED } from "@/lib/partners";

export const metadata: Metadata = {
  title: "Terms of Service",
  description: "The terms for using Landfall, including Pro passes and the API.",
  alternates: { canonical: "/terms" },
};

export default function TermsPage() {
  return (
    <LegalPage
      eyebrow="Terms"
      title="Terms of Service"
      intro={<>These terms cover your use of Landfall (landfall.works), its accounts, Pro passes and API. By using the site you agree to them.</>}
      sections={[
        {
          title: "Who we are",
          body: (
            <p>
              Landfall is run by {OPERATOR}, an individual based in {OPERATOR_PLACE} (“we”, “us”). You can reach us at{" "}
              <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>.
            </p>
          ),
        },
        {
          title: "What Landfall is",
          body: (
            <>
              <p>
                Landfall shows which employers are licensed to sponsor work visas in the UK, the Netherlands and Denmark, which file
                H-1B petitions in the US, and the roles they list on their own job boards. It is compiled from official public
                registers and companies’ public job feeds.
              </p>
              <p>
                It is information, not legal or immigration advice. A listing means an employer can sponsor, not that it will
                sponsor you, and data can be incomplete or out of date. Check with the official source and the employer before you
                rely on it. Apply for roles on the employer’s own site; we are not part of any hiring process.
              </p>
            </>
          ),
        },
        {
          title: "Your account",
          body: (
            <p>
              You can use Landfall without an account. If you create one, keep your sign-in secure and give a real email address.
              You can delete your account and everything saved in it at any time from your account page. We may suspend accounts
              used to break these terms or the law.
            </p>
          ),
        },
        {
          title: "Free and Pro",
          body: (
            <>
              <p>
                Landfall’s Free plan costs nothing. Pro is a pass for a fixed period (for example one or three months) bought with a
                single payment. It does not renew automatically. When a pass ends you return to Free and keep everything you saved.
              </p>
              <p>
                What each plan includes is listed on the <Link href="/pricing">pricing page</Link>. Prices are shown before you pay and
                can differ by country. Any sales tax is shown at checkout.
              </p>
            </>
          ),
        },
        {
          title: "Payments",
          body: (
            <p>
              Our order process is conducted by our online reseller Paddle.com. Paddle.com is the Merchant of Record for all our
              orders. Paddle provides all customer service inquiries and handles returns. Your purchase is also covered by{" "}
              <a href="https://www.paddle.com/legal/checkout-buyer-terms" target="_blank" rel="noopener">Paddle’s buyer terms</a>.
            </p>
          ),
        },
        {
          title: "Refunds",
          body: (
            <p>
              You can get a full refund within 14 days of buying a Pro pass. See the <Link href="/refunds">Refund Policy</Link>.
            </p>
          ),
        },
        {
          title: "The API",
          body: (
            <p>
              Personal API keys let you read Landfall’s directory and jobs data from your own code, within the limits of your plan.
              Keep your keys private and don’t share them. Don’t use the API or the site to copy the directory in bulk to resell or
              republish as your own service.
            </p>
          ),
        },
        {
          title: "Partner links",
          body: (
            <p>
              Some links are marked “Partner”. If you sign up to a partner’s service through one, we may earn a commission at no
              cost to you. Partners don’t affect which jobs or companies we show.
              {PARTNERS_ENABLED && <> See <Link href="/partners">Partners</Link>.</>}
            </p>
          ),
        },
        {
          title: "Fair use",
          body: (
            <p>
              Don’t use Landfall for anything unlawful, try to break or overload it, get around its limits, or access other people’s
              accounts.
            </p>
          ),
        },
        {
          title: "Liability",
          body: (
            <p>
              We work to keep Landfall accurate and available, but it is provided as it is, without guarantees. As far as the law
              allows, we are not liable for indirect losses, such as a missed job or visa decision, and our total liability to you
              is limited to what you paid us in the 12 months before the claim. Nothing in these terms limits rights you have under
              the consumer laws of the country you live in.
            </p>
          ),
        },
        {
          title: "Changes",
          body: (
            <p>
              We may update these terms as Landfall changes. If a change matters to you, we will say so on the site or by email
              before it applies. The date at the top shows the latest version.
            </p>
          ),
        },
      ]}
    />
  );
}
