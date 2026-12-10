import type { Metadata } from "next";
import { IntelligenceHub } from "@/components/intelligence/intelligence-hub";

export const metadata: Metadata = {
  title: "Market Intelligence · MbareTrade AI",
};

// Intentionally gated by <AuthGate> in layout.tsx until /api/auth/me confirms the session (ADR-0007).
export const instant = false;

export default function IntelligencePage() {
  return <IntelligenceHub />;
}
