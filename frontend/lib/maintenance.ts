// Pure countdown and retry-schedule helpers for the Service Back Soon / Maintenance UI.
// No React or browser-only imports so Node unit tests can import directly.

export const RETRY_SCHEDULE_S = [15, 30, 45, 60] as const;
export const MAX_RETRY_AFTER_S = 300;
export const MAX_MAINTENANCE_WINDOW_S = 7 * 24 * 60 * 60; // 7 days

export interface CountdownParts {
  days: number;
  hours: number;
  minutes: number;
  seconds: number;
}

/**
 * Parse a scheduled return deadline from either:
 * - an ISO-8601 date/time string (`untilRaw`, e.g. `2026-12-08T18:30:00Z`), or
 * - a positive number of seconds (`durationRaw`, e.g. `"300"`).
 *
 * Returns an epoch-millisecond timestamp in `(nowMs, nowMs + 7 days]`, or `null` if unset/invalid/past.
 */
export function parseMaintenanceUntil(
  untilRaw: string | null | undefined,
  durationRaw?: string | null,
  nowMs: number = Date.now(),
): number | null {
  const maxMs = nowMs + MAX_MAINTENANCE_WINDOW_S * 1000;

  if (untilRaw && untilRaw.trim()) {
    const parsed = Date.parse(untilRaw.trim());
    if (Number.isFinite(parsed) && parsed > nowMs) {
      return Math.min(parsed, maxMs);
    }
  }

  if (durationRaw && durationRaw.trim()) {
    const secs = Number(durationRaw.trim());
    if (Number.isFinite(secs) && secs > 0) {
      const clampedS = Math.min(Math.floor(secs), MAX_MAINTENANCE_WINDOW_S);
      if (clampedS > 0) return nowMs + clampedS * 1000;
    }
  }

  return null;
}

/**
 * Choose the next automatic reconnect delay in seconds.
 * Honors a positive server `Retry-After` hint (capped at 5 minutes); otherwise steps gently
 * through 15s -> 30s -> 45s -> 60s so we reconnect fast without hammering a restarting server.
 */
export function nextRetryDelayS(attempt: number, serverRetryAfterS?: number | null): number {
  if (typeof serverRetryAfterS === "number" && Number.isFinite(serverRetryAfterS) && serverRetryAfterS > 0) {
    return Math.min(Math.max(1, Math.ceil(serverRetryAfterS)), MAX_RETRY_AFTER_S);
  }
  const idx = Math.min(Math.max(0, Math.floor(attempt)), RETRY_SCHEDULE_S.length - 1);
  return RETRY_SCHEDULE_S[idx];
}

/** Split non-negative seconds into days, hours, minutes and seconds for display tiles. */
export function splitCountdown(totalSeconds: number): CountdownParts {
  const safe = Number.isFinite(totalSeconds) ? Math.max(0, Math.floor(totalSeconds)) : 0;
  const days = Math.floor(safe / 86_400);
  const hours = Math.floor((safe % 86_400) / 3_600);
  const minutes = Math.floor((safe % 3_600) / 60);
  const seconds = safe % 60;
  return { days, hours, minutes, seconds };
}

/** Zero-pad a non-negative integer to at least two digits ("05", "12"). */
export function padTwo(value: number): string {
  const safe = Number.isFinite(value) ? Math.max(0, Math.floor(value)) : 0;
  return String(safe).padStart(2, "0");
}

/**
 * Elapsed progress percentage (0..100) for a countdown bar.
 * Starts at 0 when `remainingS === totalS` and reaches 100 when `remainingS === 0`.
 */
export function countdownProgress(remainingS: number, totalS: number): number {
  if (!Number.isFinite(totalS) || totalS <= 0) return 100;
  const clamped = Math.min(Math.max(0, remainingS), totalS);
  return Math.round(((totalS - clamped) / totalS) * 100);
}
