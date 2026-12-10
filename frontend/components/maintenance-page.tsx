"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";
import { ServiceUnavailable } from "@/components/auth/gate-states";
import { probeMe } from "@/lib/api";
import { asApiError } from "@/lib/errors";
import { parseMaintenanceUntil } from "@/lib/maintenance";

/**
 * Dedicated maintenance route (`/maintenance`).
 * Supports optional query parameters for operators / AI Engineers:
 * - `?until=2026-12-08T18:00:00Z` -> scheduled ISO return time
 * - `?in=300` -> countdown in seconds from page load
 * - `?preview=1` -> stay on this page even if the backend responds (design preview mode)
 */
export function MaintenanceView() {
  const router = useRouter();
  const params = useSearchParams();

  const preview = params.get("preview") === "1";
  const untilParam = params.get("until");
  const inParam = params.get("in");

  const scheduledUntilMs = useMemo(() => {
    return parseMaintenanceUntil(
      untilParam ?? process.env.NEXT_PUBLIC_MAINTENANCE_UNTIL,
      inParam,
    );
  }, [untilParam, inParam]);

  const handleRetry = useCallback(async () => {
    if (preview) {
      await new Promise((resolve) => window.setTimeout(resolve, 600));
      return;
    }
    try {
      await probeMe();
      router.replace("/");
    } catch (e) {
      const err = asApiError(e);
      // 401 means the server IS back online — send the user cleanly to sign in.
      if (err.status === 401) {
        router.replace("/signin");
      }
    }
  }, [preview, router]);

  return <ServiceUnavailable onRetry={handleRetry} scheduledUntilMs={scheduledUntilMs} />;
}
