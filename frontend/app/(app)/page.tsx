import { AppShell } from "@/components/app-shell";

// Intentionally gated by <AuthGate> in layout.tsx until /api/auth/me confirms the session (ADR-0007).
export const instant = false;

export default function Home() {
  return <AppShell />;
}
