import type { Metadata } from "next";
import { SmsSimulator } from "@/components/sms/sms-simulator";

export const metadata: Metadata = { title: "SMS simulator · MbareTrade AI" };

// Intentionally gated by <AuthGate> in layout.tsx until /api/auth/me confirms the session (ADR-0007).
export const instant = false;

export default function SmsPage() {
  return <SmsSimulator />;
}
