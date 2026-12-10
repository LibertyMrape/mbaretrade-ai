"use client";

import {
  Activity,
  Clock,
  Pause,
  Play,
  RefreshCw,
  ShieldCheck,
  Volume2,
  VolumeX,
  WifiOff,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BrandMark } from "@/components/brand-mark";
import { useLanguage } from "@/components/language-provider";
import { LanguageSwitcher } from "@/components/language-switcher";
import { SetupSkeleton } from "@/components/session-setup";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useCountdown } from "@/hooks/use-countdown";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import {
  countdownProgress,
  nextRetryDelayS,
  padTwo,
  parseMaintenanceUntil,
  splitCountdown,
} from "@/lib/maintenance";

/**
 * Shown while `GET /api/auth/me` is in flight. Same header height and page frame as the app,
 * so nothing jumps when the real screen arrives, and nothing of the app is revealed early.
 */
export function GateSkeleton() {
  return (
    <div className="flex min-h-dvh flex-col" role="status" aria-label="Checking your session">
      <header className="h-14 shrink-0 border-b bg-background/80">
        <div className="mx-auto flex h-14 w-full items-center gap-2 px-4 sm:px-6">
          <p className="flex items-center gap-2 text-[15px] font-semibold tracking-tight">
            <BrandMark />
            MbareTrade AI
          </p>
          <div className="ml-auto flex items-center gap-2" aria-hidden>
            <Skeleton className="hidden h-8 w-36 rounded-md md:block" />
            <Skeleton className="h-7 w-24 rounded-full" />
            <Skeleton className="size-8 rounded-full" />
          </div>
        </div>
      </header>
      <div className="flex min-h-11 shrink-0 items-center border-b px-4 sm:px-6" aria-hidden>
        <Skeleton className="h-4 w-48" />
      </div>
      <main className="flex flex-1 flex-col">
        <SetupSkeleton />
      </main>
    </div>
  );
}

export interface ServiceUnavailableProps {
  onRetry: () => void | Promise<void>;
  /** Optional Retry-After hint (in seconds) returned by the backend. */
  retryAfterS?: number | null;
  /** Optional scheduled maintenance return timestamp (epoch ms). Falls back to NEXT_PUBLIC_MAINTENANCE_UNTIL. */
  scheduledUntilMs?: number | null;
  /** Optional custom operator status note. Falls back to NEXT_PUBLIC_MAINTENANCE_MESSAGE. */
  customMessage?: string | null;
}

function formatClockTime(ms: number): string {
  return new Intl.DateTimeFormat(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date(ms));
}

function getEnvScheduledUntil(): number | null {
  return parseMaintenanceUntil(process.env.NEXT_PUBLIC_MAINTENANCE_UNTIL);
}

function getEnvMessage(): string | null {
  const raw = process.env.NEXT_PUBLIC_MAINTENANCE_MESSAGE?.trim();
  return raw ? raw : null;
}

/**
 * Well-designed "Sorry for the inconvenience — we'll be back soon" maintenance & outage screen
 * with a live countdown timer, automatic reconnection backoff, dark/light mode, trilingual copy
 * (en/sn/nd) and TTS read-aloud. Never falls back to a mock (ADR-0007).
 */
export function ServiceUnavailable({
  onRetry,
  retryAfterS = null,
  scheduledUntilMs,
  customMessage,
}: ServiceUnavailableProps) {
  const { language, t, tts } = useLanguage();
  const m = t.maintenance;

  const initialScheduledUntil = useMemo(() => {
    if (scheduledUntilMs !== undefined) return scheduledUntilMs;
    return getEnvScheduledUntil();
  }, [scheduledUntilMs]);

  const operatorNote = customMessage !== undefined ? customMessage : getEnvMessage();

  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [paused, setPaused] = useState(false);
  const [stillOffline, setStillOffline] = useState(false);
  const [lastCheckedMs, setLastCheckedMs] = useState<number | null>(null);

  // Target deadline for the active countdown (null when paused or checking).
  const [countdownWindow, setCountdownWindow] = useState<{
    untilMs: number;
    totalS: number;
    mode: "scheduled" | "auto";
  } | null>(() => {
    const now = Date.now();
    if (initialScheduledUntil !== null && initialScheduledUntil > now) {
      return {
        untilMs: initialScheduledUntil,
        totalS: Math.max(1, Math.ceil((initialScheduledUntil - now) / 1000)),
        mode: "scheduled",
      };
    }
    const delayS = nextRetryDelayS(0, retryAfterS);
    return {
      untilMs: now + delayS * 1000,
      totalS: delayS,
      mode: "auto",
    };
  });

  const busyRef = useRef(false);
  const attemptRef = useRef(0);
  const mountedRef = useRef(true);
  const autoFiredForTargetRef = useRef<number | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const activeUntilMs = !paused && !busy && countdownWindow ? countdownWindow.untilMs : null;
  const secondsLeft = useCountdown(activeUntilMs);

  const scheduleNextAutoCheck = useCallback((nextAttempt: number, hintS?: number | null) => {
    const now = Date.now();
    const delayS = nextRetryDelayS(nextAttempt, hintS);
    setCountdownWindow({
      untilMs: now + delayS * 1000,
      totalS: delayS,
      mode: "auto",
    });
  }, []);

  const runRetry = useCallback(
    async (source: "manual" | "auto" | "online") => {
      if (busyRef.current) return;
      busyRef.current = true;
      setBusy(true);
      if (source === "manual") setStillOffline(false);

      const nextAttempt = attemptRef.current + 1;
      attemptRef.current = nextAttempt;
      setAttempt(nextAttempt);

      try {
        await onRetry();
      } catch {
        // Parent handler failed or stayed unavailable; recover gracefully below.
      } finally {
        if (mountedRef.current) {
          busyRef.current = false;
          setBusy(false);
          setLastCheckedMs(Date.now());
          if (source === "manual") setStillOffline(true);
          scheduleNextAutoCheck(nextAttempt, null);
        }
      }
    },
    [onRetry, scheduleNextAutoCheck],
  );

  // Trigger automatic check once when the active countdown reaches zero.
  useEffect(() => {
    if (paused || busy || !countdownWindow) return;
    if (secondsLeft > 0) return;
    if (autoFiredForTargetRef.current === countdownWindow.untilMs) return;
    autoFiredForTargetRef.current = countdownWindow.untilMs;
    const timer = window.setTimeout(() => {
      void runRetry("auto");
    }, 0);
    return () => window.clearTimeout(timer);
  }, [paused, busy, countdownWindow, secondsLeft, runRetry]);

  // If the user's device regains network connectivity, retry immediately.
  useEffect(() => {
    const handleOnline = () => {
      if (!paused && !busyRef.current) {
        void runRetry("online");
      }
    };
    window.addEventListener("online", handleOnline);
    return () => window.removeEventListener("online", handleOnline);
  }, [paused, runRetry]);

  const togglePause = () => {
    if (paused) {
      setPaused(false);
      const now = Date.now();
      if (initialScheduledUntil !== null && initialScheduledUntil > now) {
        setCountdownWindow({
          untilMs: initialScheduledUntil,
          totalS: Math.max(1, Math.ceil((initialScheduledUntil - now) / 1000)),
          mode: "scheduled",
        });
      } else {
        scheduleNextAutoCheck(attemptRef.current, null);
      }
    } else {
      setPaused(true);
    }
  };

  const parts = splitCountdown(secondsLeft);
  const progressPct = busy
    ? 100
    : paused || !countdownWindow
      ? 0
      : countdownProgress(secondsLeft, countdownWindow.totalS);

  const isScheduled = countdownWindow?.mode === "scheduled";
  const bodyCopy = isScheduled ? m.bodyScheduled : m.bodyReconnecting;

  const badgeText = busy ? m.checkingBadge : paused ? m.pausedBadge : m.statusBadge;
  const countdownHeading = busy
    ? m.countdownChecking
    : paused
      ? m.countdownPaused
      : isScheduled
        ? m.countdownLabelScheduled
        : m.countdownLabelAuto;

  const ttsId = "maintenance-notice";
  const isSpeakingThis = tts.speakingId === ttsId;
  const spokenSummary = `${m.heading}. ${bodyCopy}${operatorNote ? ` ${operatorNote}` : ""}`;

  const timeTiles = useMemo(() => {
    const tiles: Array<{ value: string; label: string }> = [];
    if (parts.days > 0) tiles.push({ value: padTwo(parts.days), label: m.unitDays });
    if (parts.days > 0 || parts.hours > 0) tiles.push({ value: padTwo(parts.hours), label: m.unitHours });
    tiles.push({ value: padTwo(parts.minutes), label: m.unitMinutes });
    tiles.push({ value: padTwo(parts.seconds), label: m.unitSeconds });
    return tiles;
  }, [parts.days, parts.hours, parts.minutes, parts.seconds, m.unitDays, m.unitHours, m.unitMinutes, m.unitSeconds]);

  return (
    <div className="relative flex min-h-dvh flex-col overflow-hidden bg-background text-foreground">
      {/* Subtle ambient light & fine architectural grid matching BrandPanel */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(90%_55%_at_50%_-10%,rgba(7,44,136,0.11)_0%,transparent_65%)] dark:bg-[radial-gradient(90%_55%_at_50%_-10%,rgba(20,224,161,0.12)_0%,transparent_65%)]"
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-[0.045] [background-image:linear-gradient(currentColor_1px,transparent_1px),linear-gradient(90deg,currentColor_1px,transparent_1px)] [background-size:44px_44px] [mask-image:radial-gradient(75%_60%_at_50%_30%,#000,transparent)] dark:opacity-[0.06]"
      />

      {/* Top chrome: brand, trilingual switcher, theme toggle */}
      <header className="relative z-10 flex h-14 shrink-0 items-center gap-2 border-b bg-background/80 px-4 backdrop-blur-sm sm:px-6">
        <p className="flex items-center gap-2 text-[15px] font-semibold tracking-tight">
          <BrandMark />
          {t.common.appName}
        </p>
        <div className="ml-auto flex items-center gap-2">
          <LanguageSwitcher />
          <ThemeToggle />
        </div>
      </header>

      {/* Main centered maintenance card */}
      <main className="relative z-10 flex flex-1 items-center justify-center px-4 py-10 sm:px-6 sm:py-14">
        <section
          role="alert"
          aria-labelledby="service-unavailable-heading"
          className="w-full max-w-xl overflow-hidden rounded-2xl border bg-card/95 shadow-sm backdrop-blur-sm"
        >
          {/* Top brand accent bar */}
          <div
            aria-hidden
            className="h-1 w-full bg-gradient-to-r from-[#072C88] via-[#14E0A1] to-[#072C88] dark:from-[#14E0A1] dark:via-[#9DB7FF] dark:to-[#14E0A1]"
          />

          <div className="p-6 sm:p-8">
            {/* Status pill + TTS Read aloud control */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="inline-flex items-center gap-2 rounded-full border border-border bg-secondary/80 px-3 py-1 text-xs font-medium text-secondary-foreground">
                <span className="relative flex size-2" aria-hidden>
                  {!paused && (
                    <span className="absolute inline-flex size-full animate-ping rounded-full bg-deal opacity-75" />
                  )}
                  <span
                    className={`relative inline-flex size-2 rounded-full ${
                      busy ? "bg-primary" : paused ? "bg-muted-foreground" : "bg-deal"
                    }`}
                  />
                </span>
                {badgeText}
              </span>

              {tts.supported && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="h-8 gap-1.5 px-2.5 text-xs text-muted-foreground hover:text-foreground"
                  onClick={() => tts.toggle(ttsId, spokenSummary, language)}
                  aria-label={isSpeakingThis ? t.common.stopReading : t.common.readAloud}
                >
                  {isSpeakingThis ? (
                    <VolumeX className="size-3.5" aria-hidden />
                  ) : (
                    <Volume2 className="size-3.5" aria-hidden />
                  )}
                  <span>{isSpeakingThis ? t.common.stopReading : t.common.readAloud}</span>
                </Button>
              )}
            </div>

            {/* Hero emblem + empathetic headline */}
            <div className="mt-6 flex flex-col items-center text-center">
              <div className="relative grid size-14 place-items-center rounded-2xl border border-border bg-accent/70 text-accent-foreground shadow-xs">
                {busy ? (
                  <RefreshCw className="size-6 animate-spin" aria-hidden />
                ) : (
                  <WifiOff className="size-6" aria-hidden />
                )}
              </div>

              <h1
                id="service-unavailable-heading"
                className="mt-5 text-2xl font-semibold tracking-[-0.02em] text-balance sm:text-[1.75rem]"
              >
                {m.heading}
              </h1>

              <p className="mt-2.5 max-w-md text-sm leading-relaxed text-muted-foreground text-pretty sm:text-[15px]">
                {bodyCopy}
              </p>

              {operatorNote && (
                <p className="mt-3 max-w-md rounded-lg border border-border/80 bg-muted/60 px-3.5 py-2 text-xs font-medium text-foreground">
                  {operatorNote}
                </p>
              )}
            </div>

            {/* Live Countdown Panel */}
            <div className="mt-7 rounded-xl border bg-muted/40 p-4 sm:p-5">
              <div className="flex items-center justify-between gap-2 text-xs font-medium text-muted-foreground">
                <span className="inline-flex items-center gap-1.5">
                  <Clock className="size-3.5" aria-hidden />
                  {countdownHeading}
                </span>
                {countdownWindow && !paused && !busy && (
                  <span className="font-mono tabular-nums text-[11px]">{progressPct}%</span>
                )}
              </div>

              {/* Segmented numeric tiles */}
              <div
                className="mt-4 flex items-center justify-center gap-2 sm:gap-3"
                aria-label={`${countdownHeading} ${timeTiles.map((tile) => `${tile.value} ${tile.label}`).join(", ")}`}
              >
                {timeTiles.map((tile, index) => (
                  <div key={tile.label} className="flex items-center gap-2 sm:gap-3">
                    <div className="flex min-w-[4.5rem] flex-col items-center rounded-xl border bg-card px-3 py-2.5 shadow-2xs sm:min-w-[5.25rem] sm:px-4 sm:py-3">
                      <span
                        className={`font-mono text-2xl font-semibold tracking-tight tabular-nums sm:text-3xl ${
                          paused ? "text-muted-foreground" : "text-foreground"
                        }`}
                      >
                        {busy ? "--" : tile.value}
                      </span>
                      <span className="mt-1 text-[11px] font-medium tracking-wide text-muted-foreground uppercase">
                        {tile.label}
                      </span>
                    </div>
                    {index < timeTiles.length - 1 && (
                      <span
                        aria-hidden
                        className="pb-4 font-mono text-xl font-semibold text-muted-foreground/60 sm:text-2xl"
                      >
                        :
                      </span>
                    )}
                  </div>
                ))}
              </div>

              {/* Smooth progress track */}
              <div
                className="mt-4 h-1.5 w-full overflow-hidden rounded-full bg-border/80"
                role="progressbar"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={progressPct}
                aria-label={countdownHeading}
              >
                <div
                  className={`h-full rounded-full transition-[width] duration-700 ease-linear ${
                    busy
                      ? "w-full animate-pulse bg-primary"
                      : paused
                        ? "bg-muted-foreground/40"
                        : "bg-primary dark:bg-deal"
                  }`}
                  style={{ width: `${progressPct}%` }}
                />
              </div>

              {/* Screen-reader live status (announces state changes without every-second spam) */}
              <p className="sr-only" aria-live="polite">
                {busy ? m.countdownChecking : stillOffline ? m.stillOfflineNotice : badgeText}
              </p>

              {stillOffline && !busy && (
                <p className="mt-3 text-center text-xs text-muted-foreground">{m.stillOfflineNotice}</p>
              )}
            </div>

            {/* Action buttons */}
            <div className="mt-6 flex flex-col gap-2.5 sm:flex-row sm:justify-center">
              <Button
                type="button"
                className="h-11 gap-2 px-6 sm:h-10"
                disabled={busy}
                onClick={() => void runRetry("manual")}
              >
                <RefreshCw className={`size-4 ${busy ? "animate-spin" : ""}`} aria-hidden />
                {busy ? m.checkingNow : m.checkNow}
              </Button>
              <Button
                type="button"
                variant="outline"
                className="h-11 gap-2 px-5 sm:h-10"
                disabled={busy}
                onClick={togglePause}
              >
                {paused ? <Play className="size-4" aria-hidden /> : <Pause className="size-4" aria-hidden />}
                {paused ? m.resumeAuto : m.pauseAuto}
              </Button>
            </div>

            {/* Reassurance cards */}
            <div className="mt-7 grid gap-3 border-t pt-5 sm:grid-cols-2">
              <div className="flex items-start gap-3 rounded-xl bg-muted/35 p-3">
                <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg bg-deal-wash text-deal-text">
                  <ShieldCheck className="size-4" aria-hidden />
                </span>
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-foreground">{m.safeDealsTitle}</p>
                  <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">{m.safeDealsBody}</p>
                </div>
              </div>
              <div className="flex items-start gap-3 rounded-xl bg-muted/35 p-3">
                <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg bg-accent text-accent-foreground">
                  <Activity className="size-4" aria-hidden />
                </span>
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-foreground">{m.autoReconnectTitle}</p>
                  <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">{m.autoReconnectBody}</p>
                </div>
              </div>
            </div>

            {/* Quiet live telemetry line */}
            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
              <span>
                {lastCheckedMs !== null
                  ? formatTemplate(m.lastChecked, { time: formatClockTime(lastCheckedMs) })
                  : m.notCheckedYet}
              </span>
              {attempt > 0 && (
                <span className="font-mono tabular-nums">
                  {formatTemplate(m.attemptCount, { count: String(attempt) })}
                </span>
              )}
            </div>
          </div>
        </section>
      </main>

      <footer className="relative z-10 border-t bg-background/70 px-4 py-3 text-center text-xs text-muted-foreground backdrop-blur-sm">
        {m.footerNote}
      </footer>
    </div>
  );
}
