// Idle-timeout arithmetic for the session warning dialog. Pure, so it is unit-tested.
//
// The server owns the session (15 min idle, 8 h absolute; every authenticated request
// slides the idle deadline). The browser cannot read the cookie, so it mirrors the deadline
// from `GET /api/auth/me` and re-anchors it after every successful authenticated request.
//
// Clock skew: the server's ISO timestamps are compared with the browser clock. The idle
// *window* is measured once from /me (which itself slides the deadline, so the window is the
// full configured timeout) and sanity-clamped; if it looks wrong we fall back to 15 min.

export const DEFAULT_IDLE_WINDOW_MS = 15 * 60 * 1000;
export const WARN_BEFORE_MS = 2 * 60 * 1000;
const MIN_WINDOW_MS = 60 * 1000;
const MAX_WINDOW_MS = 24 * 60 * 60 * 1000;

/** The idle window implied by a fresh /me response, clamped to something plausible. */
export function idleWindowFromMe(idleExpiresAtIso: string, nowMs: number): number {
  const at = Date.parse(idleExpiresAtIso);
  if (Number.isNaN(at)) return DEFAULT_IDLE_WINDOW_MS;
  const w = at - nowMs;
  if (w < MIN_WINDOW_MS || w > MAX_WINDOW_MS) return DEFAULT_IDLE_WINDOW_MS;
  return w;
}

/**
 * The local deadline after activity at `nowMs`: the idle window from now, but never past
 * the absolute expiry (when that timestamp is usable).
 */
export function nextDeadline(nowMs: number, idleWindowMs: number, absoluteExpiresAtIso: string | null): number {
  const idle = nowMs + idleWindowMs;
  if (!absoluteExpiresAtIso) return idle;
  const abs = Date.parse(absoluteExpiresAtIso);
  if (Number.isNaN(abs) || abs <= nowMs) return idle;
  return Math.min(idle, abs);
}

export type IdlePhase = "active" | "warning" | "expired";

export function idlePhase(deadlineMs: number, nowMs: number, warnBeforeMs: number = WARN_BEFORE_MS): IdlePhase {
  const left = deadlineMs - nowMs;
  if (left <= 0) return "expired";
  if (left <= warnBeforeMs) return "warning";
  return "active";
}
