import type { Metadata } from "next";
import { MarketDashboard } from "@/components/market/market-dashboard";

export const metadata: Metadata = { title: "Market prices · MbareTrade AI" };

// Intentionally gated by <AuthGate> in layout.tsx until /api/auth/me confirms the session (ADR-0007).
export const instant = false;

export default function MarketPage() {
  return <MarketDashboard />;
}
