import type { Metadata } from "next";
import Link from "next/link";
import { LegalPage } from "@/components/legal-page";

export const metadata: Metadata = { title: "Terms · MbareTrade AI" };

export default function TermsPage() {
  return (
    <LegalPage title="Terms of use" updated="8 December 2026">
      <section aria-labelledby="what">
        <h2 id="what">What this is</h2>
        <p>
          MbareTrade AI is a demonstration of an automated negotiation agent for produce trading at Mbare Musika. Deals
          agreed here are simulations. They are not orders, contracts or offers to buy or sell real goods, and no money
          changes hands.
        </p>
      </section>
      <section aria-labelledby="account">
        <h2 id="account">Your account</h2>
        <ul>
          <li>Give a real email address and keep your password to yourself.</li>
          <li>You are responsible for what happens in your account. Sign out on shared devices.</li>
          <li>You can delete your account at any time from the Account page.</li>
        </ul>
      </section>
      <section aria-labelledby="use">
        <h2 id="use">Fair use</h2>
        <ul>
          <li>Do not try to break, overload or get around the security of the service.</li>
          <li>Do not use it to harass anyone or to send unlawful content.</li>
          <li>We may limit or close accounts that misuse the service.</li>
        </ul>
      </section>
      <section aria-labelledby="no-advice">
        <h2 id="no-advice">No advice, no guarantee</h2>
        <p>
          Market prices shown are guides for the simulation, not financial or trading advice. The service is provided
          as is, may change or stop at any time, and negotiations may be lost when the server restarts.
        </p>
      </section>
      <section aria-labelledby="privacy">
        <h2 id="privacy">Privacy</h2>
        <p>
          How we handle your data is described in the <Link href="/privacy">Privacy notice</Link>.
        </p>
      </section>
    </LegalPage>
  );
}
