import type { Metadata } from "next";
import { AccountPage } from "@/components/auth/account-page";

export const metadata: Metadata = { title: "Account · MbareTrade AI" };

// Intentionally gated by <AuthGate> in layout.tsx until /api/auth/me confirms the session (ADR-0007).
export const instant = false;

export default function Account() {
  return <AccountPage />;
}
