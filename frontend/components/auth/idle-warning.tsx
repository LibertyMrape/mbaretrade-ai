"use client";

import { useEffect, useRef, useState } from "react";
import { Clock } from "lucide-react";
import { toast } from "sonner";
import { describeCountdown, formatCountdown } from "@/lib/auth/retry-after";
import { idlePhase, WARN_BEFORE_MS } from "@/lib/auth/idle";
import { asApiError } from "@/lib/errors";
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";

/** Moments at which the remaining time is announced to screen readers (seconds). */
const ANNOUNCE_AT = new Set([120, 60, 30, 10]);

/**
 * Two minutes before the idle deadline: "Are you still there?" with a countdown.
 * "Stay signed in" calls /api/auth/me (which slides the server's idle timeout).
 * At zero the user is signed out automatically.
 */
export function IdleWarning({
  deadline,
  idleMinutes,
  onStay,
  onSignOut,
  onExpire,
}: {
  deadline: number;
  idleMinutes: number;
  onStay: () => Promise<void>;
  onSignOut: () => void;
  onExpire: () => void;
}) {
  const [now, setNow] = useState(() => Date.now());
  const [busy, setBusy] = useState(false);
  const expired = useRef(false);
  const stayRef = useRef<HTMLButtonElement>(null);
  const phase = idlePhase(deadline, now);

  // Tick once a second only while warning; otherwise sleep until the warning starts.
  useEffect(() => {
    const until = deadline - WARN_BEFORE_MS - Date.now();
    if (until > 0) {
      const t = window.setTimeout(() => setNow(Date.now()), until + 50);
      return () => window.clearTimeout(t);
    }
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [deadline, phase]);

  // Re-check when the tab becomes visible again (timers are throttled in background tabs).
  useEffect(() => {
    const onVis = () => document.visibilityState === "visible" && setNow(Date.now());
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);

  useEffect(() => {
    if (phase === "expired" && !expired.current) {
      expired.current = true;
      onExpire();
    }
  }, [phase, onExpire]);

  const secondsLeft = Math.max(0, Math.ceil((deadline - now) / 1000));
  const open = phase === "warning";

  const stay = async () => {
    setBusy(true);
    try {
      await onStay();
    } catch (e) {
      const err = asApiError(e);
      // A lost session is already redirecting; anything else: say so and let the timer run.
      if (!err.isSessionLost) toast.error("Could not keep you signed in", { description: err.detail });
    } finally {
      setBusy(false);
    }
  };

  return (
    <AlertDialog
      open={open}
      onOpenChange={(o) => {
        // Escape means "I'm here".
        if (!o && open) void stay();
      }}
    >
      <AlertDialogContent
        className="sm:max-w-sm"
        onOpenAutoFocus={(e) => {
          e.preventDefault();
          stayRef.current?.focus();
        }}
      >
        <AlertDialogHeader className="items-center text-center sm:items-center sm:text-center">
          <span className="mb-1 grid size-11 place-items-center rounded-full bg-accent text-accent-foreground">
            <Clock className="size-5" aria-hidden />
          </span>
          <AlertDialogTitle>Are you still there?</AlertDialogTitle>
          <AlertDialogDescription>
            For your security, you will be signed out after {idleMinutes} minute{idleMinutes === 1 ? "" : "s"} without
            activity.
          </AlertDialogDescription>
        </AlertDialogHeader>

        <div className="flex flex-col items-center gap-3 py-1">
          <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">Signing out in</p>
          <p role="timer" aria-hidden className="price text-price-sm text-foreground">
            {formatCountdown(secondsLeft)}
          </p>
          <div className="h-1 w-full overflow-hidden rounded-full bg-muted" aria-hidden>
            <div
              className="h-full rounded-full bg-primary transition-[width] duration-1000 ease-linear"
              style={{ width: `${Math.min(100, (secondsLeft * 1000 * 100) / WARN_BEFORE_MS)}%` }}
            />
          </div>
          <p className="sr-only" aria-live="polite" aria-atomic>
            {open && ANNOUNCE_AT.has(secondsLeft) ? `Signing out in ${describeCountdown(secondsLeft)}.` : ""}
          </p>
        </div>

        <AlertDialogFooter className="sm:justify-stretch [&>*]:sm:flex-1">
          <Button variant="outline" onClick={onSignOut} disabled={busy} className="max-sm:h-11">
            Sign out
          </Button>
          <Button ref={stayRef} onClick={() => void stay()} disabled={busy} className="max-sm:h-11">
            {busy ? "Staying signed in…" : "Stay signed in"}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
