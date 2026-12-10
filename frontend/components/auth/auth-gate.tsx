"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { authApi, onAuthenticatedActivity, setSessionLostHandler } from "@/lib/api";
import { broadcastAuth, clearClientState, listenAuth } from "@/lib/auth/client-state";
import { idleWindowFromMe, nextDeadline } from "@/lib/auth/idle";
import { signinHref, type SigninReason } from "@/lib/auth/redirect";
import { asApiError } from "@/lib/errors";
import type { MeResponse } from "@/lib/types";
import { GateSkeleton, ServiceUnavailable } from "./gate-states";
import { IdleWarning } from "./idle-warning";

interface AuthContextValue {
  me: MeResponse;
  /** Re-read /api/auth/me (also slides the server's idle timeout). */
  refresh: () => Promise<void>;
  /** Revoke this session, clear client state and go to /signin. */
  signOut: (reason?: SigninReason) => Promise<void>;
  /** Clear client state and go to /signin without calling the API (the session is already gone). */
  leave: (reason: SigninReason) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/** The signed-in user. Only valid inside <AuthGate>. */
export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthGate");
  return ctx;
}

/** Null outside the gate (e.g. on /signin), so shared chrome can render without a user. */
export function useOptionalAuth(): AuthContextValue | null {
  return useContext(AuthContext);
}

function currentPath(): string {
  return `${window.location.pathname}${window.location.search}${window.location.hash}`;
}

type Phase =
  | { name: "loading" }
  | { name: "unavailable"; retryAfterS: number | null }
  | { name: "ready"; me: MeResponse };

/**
 * The real route guard. The session cookie is HttpOnly on the API origin with Path=/api, so
 * neither this app's server nor a Next proxy can see it: the check is `GET /api/auth/me` from
 * the browser. Until it succeeds nothing of the app is rendered (only a skeleton with the
 * same chrome, so there is no flash or layout jump).
 */
export function AuthGate({ children }: { children: ReactNode }) {
  const [phase, setPhase] = useState<Phase>({ name: "loading" });
  const [deadline, setDeadline] = useState<number | null>(null);
  const [idleMinutes, setIdleMinutes] = useState(15);
  const leaving = useRef(false);
  const idleWindow = useRef<number>(0);
  const absoluteExpiry = useRef<string | null>(null);

  /** Full navigation (not router.push) so every bit of in-memory state is dropped too. */
  const leave = useCallback((reason: SigninReason | null, keepNext: boolean) => {
    if (leaving.current) return;
    leaving.current = true;
    clearClientState();
    window.location.replace(signinHref(keepNext ? currentPath() : null, reason));
  }, []);

  const adoptMe = useCallback((me: MeResponse) => {
    const now = Date.now();
    idleWindow.current = idleWindowFromMe(me.session.idle_expires_at, now);
    setIdleMinutes(Math.max(1, Math.round(idleWindow.current / 60_000)));
    absoluteExpiry.current = me.session.expires_at;
    const d = nextDeadline(now, idleWindow.current, me.session.expires_at);
    setDeadline(d);
    broadcastAuth({ type: "activity", deadline: d });
    setPhase({ name: "ready", me });
  }, []);

  const load = useCallback(async () => {
    setPhase((prev) => (prev.name === "unavailable" ? prev : { name: "loading" }));
    try {
      adoptMe(await authApi.me());
    } catch (e) {
      const err = asApiError(e);
      if (err.isSessionLost) return; // the session-lost handler is already redirecting
      setPhase({ name: "unavailable", retryAfterS: err.retryAfterS ?? null });
    }
  }, [adoptMe]);

  // Any 401 from any API call (except a wrong password) -> /signin?next=<here>.
  useEffect(
    () =>
      setSessionLostHandler((err) => {
        leave(err.code === "session_expired" ? "expired" : null, true);
      }),
    [leave],
  );

  // Every successful authenticated request slid the server's idle timeout: mirror it.
  useEffect(
    () =>
      onAuthenticatedActivity(() => {
        if (!idleWindow.current) return;
        const d = nextDeadline(Date.now(), idleWindow.current, absoluteExpiry.current);
        setDeadline(d);
        broadcastAuth({ type: "activity", deadline: d });
      }),
    [],
  );

  // Other tabs: activity there keeps this tab's warning honest; sign-out there signs out here.
  useEffect(
    () =>
      listenAuth((msg) => {
        if (msg.type === "signed_out") leave("signed_out", false);
        else setDeadline((d) => (d === null ? d : Math.max(d, msg.deadline)));
      }),
    [leave],
  );

  useEffect(() => {
    // Initial session check on mount. The state updates happen after the awaited request.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  const refresh = useCallback(async () => {
    adoptMe(await authApi.me());
  }, [adoptMe]);

  const signOut = useCallback(
    async (reason: SigninReason = "signed_out") => {
      if (leaving.current) return;
      try {
        await authApi.signout();
      } catch {
        /* Already signed out or unreachable: still clear this browser and leave. */
      }
      broadcastAuth({ type: "signed_out" });
      leave(reason, false);
    },
    [leave],
  );

  const value = useMemo<AuthContextValue | null>(
    () =>
      phase.name === "ready"
        ? { me: phase.me, refresh, signOut, leave: (reason: SigninReason) => leave(reason, false) }
        : null,
    [phase, refresh, signOut, leave],
  );

  if (phase.name === "loading") return <GateSkeleton />;
  if (phase.name === "unavailable") {
    return <ServiceUnavailable onRetry={load} retryAfterS={phase.retryAfterS} />;
  }

  return (
    <AuthContext.Provider value={value}>
      {children}
      {deadline !== null && (
        <IdleWarning
          deadline={deadline}
          idleMinutes={idleMinutes}
          onStay={refresh} onSignOut={() => signOut("signed_out")} onExpire={() => signOut("expired")} />
      )}
    </AuthContext.Provider>
  );
}
