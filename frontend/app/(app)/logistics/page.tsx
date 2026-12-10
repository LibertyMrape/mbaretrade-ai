import type { Metadata } from "next";
import { LogisticsPlanner } from "@/components/logistics/logistics-planner";

export const metadata: Metadata = { title: "Arrival planner · MbareTrade AI" };

// Intentionally gated by <AuthGate> in layout.tsx until /api/auth/me confirms the session (ADR-0007).
export const instant = false;

export default function LogisticsPage() {
  return <LogisticsPlanner />;
}
