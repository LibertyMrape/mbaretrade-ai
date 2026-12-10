import type { ReactNode } from "react";
import { AuthGate } from "@/components/auth/auth-gate";

/** Everything in this group needs a signed-in user. See AuthGate for why the check is client-side. */
export default function AppLayout({ children }: { children: ReactNode }) {
  return <AuthGate>{children}</AuthGate>;
}
