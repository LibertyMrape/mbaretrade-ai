import type { Metadata } from "next";
import Link from "next/link";
import { LegalPage } from "@/components/legal-page";

export const metadata: Metadata = { title: "Privacy notice · MbareTrade AI" };

export default function PrivacyPage() {
  return (
    <LegalPage title="Privacy notice" updated="8 December 2026">
      <section>
        <p>
          MbareTrade AI is a demonstration negotiation agent for produce trading at Mbare Musika, Harare. This notice explains,
          in plain terms, what it collects and why.
        </p>
      </section>

      <section aria-labelledby="collect">
        <h2 id="collect">What we collect</h2>
        <ul>
          <li>
            <strong>Account:</strong> your email address, the display name you choose, and your password. The password
            is stored only as a one-way hash, never in readable form.
          </li>
          <li>
            <strong>Negotiations:</strong> the transcripts of your negotiations with the agent, including the messages
            you type and the offers made.
          </li>
          <li>
            <strong>Security records:</strong> sign-in and sign-out events with a timestamp and your IP address, used to
            stop password guessing and investigate misuse.
          </li>
        </ul>
      </section>

      <section aria-labelledby="share">
        <h2 id="share">Who else sees it</h2>
        <ul>
          <li>
            <strong>Language model (live mode only):</strong> when the app runs in live mode, your negotiation messages
            and the public details of the scenario (item, unit, currency, market prices) are sent to the configured language
            model service so the agent can understand and phrase replies. The agent&apos;s private price limit is never
            sent. In mock mode nothing leaves the server.
          </li>
          <li>
            <strong>Voice input:</strong> if you use the microphone, your browser&apos;s built-in speech recognition
            turns speech into text. Depending on your browser, audio may be sent to the browser maker&apos;s speech
            service. We never receive your audio, only the text you choose to send.
          </li>
          <li>We do not sell your data or use it for advertising.</li>
        </ul>
      </section>

      <section aria-labelledby="keep">
        <h2 id="keep">How long we keep it</h2>
        <ul>
          <li>Sign-in sessions end after 15 minutes of inactivity, or 8 hours at most.</li>
          <li>
            Negotiations are held in the server&apos;s memory only. They are lost when the server restarts and are not
            backed up.
          </li>
          <li>Your account is kept until you delete it.</li>
          <li>Security records are kept by the operator for security purposes. The retention period is still to be set.</li>
        </ul>
      </section>

      <section aria-labelledby="browser">
        <h2 id="browser">What is stored in your browser</h2>
        <p>
          One strictly necessary session cookie keeps you signed in. Your browser also remembers display preferences
          (theme, view, whether you have seen the tour or agreed to voice input) and the ID of your open negotiation.
          The negotiation ID is cleared when you sign out.
        </p>
      </section>

      <section aria-labelledby="rights">
        <h2 id="rights">Your choices</h2>
        <ul>
          <li>
            <strong>Export:</strong> download your profile and negotiations as a file from{" "}
            <Link href="/account">Account</Link> → Download my data.
          </li>
          <li>
            <strong>Delete:</strong> delete your account and negotiations from <Link href="/account">Account</Link> →
            Delete account. This cannot be undone.
          </li>
          <li>For anything else, contact the operator of this deployment.</li>
        </ul>
      </section>
    </LegalPage>
  );
}
