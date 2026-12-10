// Client-side state that must not outlive a signed-in session, plus a cross-tab channel so
// signing out (or activity) in one tab is reflected in the others.

import { clearSessionId } from "../session-store";

/**
 * Pure display preferences that are safe to keep across users on one device. Everything else
 * under the `mbaretrade.` prefix (the open negotiation's session_id, anything added later) is
 * removed on sign-out. The demo-mode account store is kept so a demo account still exists.
 */
const KEEP_KEYS = new Set(["mbaretrade.view", "mbaretrade.onboarded", "mbaretrade.voice_consent", "mbaretrade.mock.auth"]);
const PREFIX = "mbaretrade.";

function purge(storage: Storage | undefined) {
  if (!storage) return;
  const doomed: string[] = [];
  for (let i = 0; i < storage.length; i++) {
    const k = storage.key(i);
    if (k && k.startsWith(PREFIX) && !KEEP_KEYS.has(k)) doomed.push(k);
  }
  doomed.forEach((k) => storage.removeItem(k));
}

/** Remove stored negotiation and session data from this browser. In-memory state is dropped by a full navigation. */
export function clearClientState(): void {
  clearSessionId();
  try {
    purge(window.localStorage);
  } catch {
    /* storage unavailable */
  }
  try {
    purge(window.sessionStorage);
  } catch {
    /* storage unavailable */
  }
}

// ---------------------------------------------------------------------------
// Cross-tab messages. Carry no secrets: only an event name and a local deadline.
// ---------------------------------------------------------------------------

export type AuthBroadcast = { type: "signed_out" } | { type: "activity"; deadline: number };

const CHANNEL = "mbaretrade-auth";

export function broadcastAuth(msg: AuthBroadcast): void {
  try {
    const ch = new BroadcastChannel(CHANNEL);
    ch.postMessage(msg);
    ch.close();
  } catch {
    /* BroadcastChannel unavailable: other tabs find out on their next request */
  }
}

export function listenAuth(onMessage: (msg: AuthBroadcast) => void): () => void {
  let ch: BroadcastChannel | null = null;
  try {
    ch = new BroadcastChannel(CHANNEL);
    ch.onmessage = (e: MessageEvent) => {
      const d = e.data as Partial<AuthBroadcast> | null;
      if (d && d.type === "signed_out") onMessage({ type: "signed_out" });
      else if (d && d.type === "activity" && typeof d.deadline === "number" && Number.isFinite(d.deadline)) {
        onMessage({ type: "activity", deadline: d.deadline });
      }
    };
  } catch {
    /* unsupported */
  }
  return () => ch?.close();
}
