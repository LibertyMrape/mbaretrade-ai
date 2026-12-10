import type { Metadata } from "next";
import { Suspense } from "react";
import { GateSkeleton } from "@/components/auth/gate-states";
import { MaintenanceView } from "@/components/maintenance-page";

export const metadata: Metadata = {
  title: "We’ll be back soon · MbareTrade AI",
  description: "MbareTrade AI is temporarily paused for maintenance and will return shortly.",
};

export default function MaintenancePage() {
  // useSearchParams (for ?until=, ?in=, ?preview=1) needs a Suspense boundary under cacheComponents.
  return (
    <Suspense fallback={<GateSkeleton />}>
      <MaintenanceView />
    </Suspense>
  );
}
