"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Loader2, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { authApi, DEMO_LOGIN, probeMe } from "@/lib/api";
import { clearClientState } from "@/lib/auth/client-state";
import { emailShapeError, normaliseEmail } from "@/lib/auth/password-policy";
import { parseSigninReason, safeNextPath, SIGNIN_REASON_TEXT } from "@/lib/auth/redirect";
import { describeCountdown, formatCountdown } from "@/lib/auth/retry-after";
import { asApiError, type ApiError } from "@/lib/errors";
import { useCountdown } from "@/hooks/use-countdown";
import { useFocusAlert } from "@/hooks/use-focus-alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { describedBy, Field } from "./field";
import { FormAlert } from "./form-alert";
import { PasswordInput } from "./password-input";

/** Fixed copy: never echo the server's detail for credential failures (no enumeration hints). */
const INVALID_CREDENTIALS = "Email or password is incorrect.";

type FormError =
  | { kind: "invalid" }
  | { kind: "throttled"; until: number | null }
  | { kind: "unavailable" }
  | { kind: "other"; text: string };

function toFormError(err: ApiError): FormError {
  if (err.isUnreachable) return { kind: "unavailable" };
  if (err.status === 429 || err.code === "too_many_attempts") {
    return { kind: "throttled", until: err.retryAfterS ? Date.now() + err.retryAfterS * 1000 : null };
  }
  if (err.code === "invalid_credentials" || err.status === 401) return { kind: "invalid" };
  if (err.code === "csrf_failed") return { kind: "other", text: "A security check failed. Reload the page and try again." };
  if (err.status >= 500) return { kind: "unavailable" };
  return { kind: "other", text: err.detail };
}

export function SigninForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNextPath(params.get("next"));
  const reason = parseSigninReason(params.get("reason"));

  // Unique per instance: Cache Components keeps hidden routes in the DOM (no duplicate ids).
  const uid = useId();
  const ids = { email: `${uid}-email`, password: `${uid}-password` };
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{ email?: string; password?: string }>({});
  const [formError, setFormError] = useState<FormError | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [offlineAtLoad, setOfflineAtLoad] = useState(false);

  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const [alertRef, focusAlert] = useFocusAlert();

  const throttledUntil = formError?.kind === "throttled" ? formError.until : null;
  const secondsLeft = useCountdown(throttledUntil);
  const locked = formError?.kind === "throttled" && throttledUntil !== null && secondsLeft > 0;

  // Already signed in? Go straight on. Unreachable? Say so before the user types anything.
  useEffect(() => {
    let cancelled = false;
    probeMe()
      .then(() => {
        if (!cancelled) router.replace(next);
      })
      .catch((e) => {
        if (!cancelled && asApiError(e).isUnreachable) setOfflineAtLoad(true);
      });
    return () => {
      cancelled = true;
    };
  }, [next, router]);

  // Account deletion lands here: confirm it with a toast as well as the inline note.
  useEffect(() => {
    if (reason !== "deleted") return;
    const t = window.setTimeout(() => toast.success("Account deleted", { description: SIGNIN_REASON_TEXT.deleted }), 0);
    return () => window.clearTimeout(t);
  }, [reason]);

  // When the lockout ends, clear the message so the form reads as usable again.
  useEffect(() => {
    if (formError?.kind === "throttled" && throttledUntil !== null && secondsLeft === 0) {
      const t = window.setTimeout(() => setFormError(null), 0);
      return () => window.clearTimeout(t);
    }
  }, [formError, throttledUntil, secondsLeft]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submitting || locked) return;

    const errs: typeof fieldErrors = {};
    const emailErr = emailShapeError(email);
    if (emailErr) errs.email = emailErr;
    if (!password) errs.password = "Enter your password.";
    setFieldErrors(errs);
    setFormError(null);
    if (errs.email) return emailRef.current?.focus();
    if (errs.password) return passwordRef.current?.focus();

    setSubmitting(true);
    try {
      await authApi.signin({ email: normaliseEmail(email), password });
      // A different person may have used this browser before: start clean. The page stays
      // mounted (hidden) after navigation, so drop the typed credentials too.
      clearClientState();
      setPassword("");
      setEmail("");
      router.replace(next);
    } catch (err) {
      const fe = toFormError(asApiError(err));
      setFormError(fe);
      setOfflineAtLoad(false);
      if (fe.kind === "invalid") setPassword("");
      setSubmitting(false);
      // Move focus to the alert (after it renders) so the reason is read first.
      focusAlert();
    }
  }

  async function onDemo() {
    if (submitting || locked) return;
    setFormError(null);
    setSubmitting(true);
    try {
      await authApi.demo();
      clearClientState();
      router.replace(next);
    } catch (err) {
      setFormError(toFormError(asApiError(err)));
      setOfflineAtLoad(false);
      setSubmitting(false);
      focusAlert();
    }
  }

  const signupHref = next !== "/" ? `/signup?next=${encodeURIComponent(next)}` : "/signup";

  return (
    <div className="grid gap-7">
      <div className="grid gap-2">
        <h1 className="text-[1.75rem] leading-tight font-semibold tracking-[-0.02em]">Sign in</h1>
        <p className="text-sm text-muted-foreground">Welcome back. Sign in to continue to the trading floor.</p>
      </div>

      {reason && !formError && (
        <FormAlert tone="info">{SIGNIN_REASON_TEXT[reason]}</FormAlert>
      )}
      {offlineAtLoad && !formError && (
        <FormAlert tone="offline" title="Service unavailable">
          We can&apos;t reach the MbareTrade server right now. You can still try to sign in.
        </FormAlert>
      )}
      {formError && (
        <FormAlert
          ref={alertRef}
          tone={formError.kind === "unavailable" ? "offline" : "error"}
          title={formError.kind === "unavailable" ? "Service unavailable" : undefined}
        >
          {formError.kind === "invalid" && INVALID_CREDENTIALS}
          {formError.kind === "unavailable" && "We can't reach the MbareTrade server right now. Try again in a moment."}
          {formError.kind === "other" && formError.text}
          {formError.kind === "throttled" &&
            (locked ? (
              <>
                Too many sign-in attempts. Try again in{" "}
                <span role="timer" aria-hidden className="font-semibold tabular-nums">
                  {formatCountdown(secondsLeft)}
                </span>
                <span className="sr-only">{describeCountdown(secondsLeft)}</span>.
              </>
            ) : (
              "Too many sign-in attempts. Wait a few minutes, then try again."
            ))}
        </FormAlert>
      )}

      {DEMO_LOGIN && (
        <div className="grid gap-3 rounded-xl border border-dashed border-primary/40 bg-primary/5 p-4">
          <p className="text-sm text-muted-foreground">
            Just looking? Skip sign-up: a throwaway guest account takes you straight to the trading floor.
          </p>
          <Button
            type="button"
            size="lg"
            variant="secondary"
            className="h-11 w-full"
            onClick={onDemo}
            disabled={submitting || locked}
            data-testid="demo-login"
          >
            <Sparkles aria-hidden />
            Try the demo (no sign-up)
          </Button>
          <p className="text-center text-xs text-muted-foreground">or sign in with your account</p>
        </div>
      )}

      <form noValidate onSubmit={onSubmit} className="grid gap-5">
        <Field id={ids.email} label="Email" error={fieldErrors.email}>
          <Input
            ref={emailRef}
            id={ids.email}
            name="email"
            type="email"
            inputMode="email"
            autoComplete="email"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            aria-invalid={fieldErrors.email ? true : undefined}
            aria-describedby={describedBy(ids.email)}
            className="max-sm:h-11"
            autoFocus
          />
        </Field>

        <Field id={ids.password} label="Password" error={fieldErrors.password}>
          <PasswordInput
            ref={passwordRef}
            id={ids.password}
            name="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            aria-invalid={fieldErrors.password ? true : undefined}
            aria-describedby={describedBy(ids.password)}
          />
        </Field>

        <Button type="submit" size="lg" className="mt-1 h-11 w-full" disabled={submitting || locked} aria-disabled={submitting || locked}>
          {submitting && <Loader2 className="animate-spin" aria-hidden />}
          {submitting ? "Signing in…" : "Sign in"}
        </Button>
      </form>

      <p className="text-center text-sm text-muted-foreground">
        New to MbareTrade AI?{" "}
        <Link href={signupHref} className="font-medium text-foreground underline underline-offset-4 hover:text-primary">
          Create an account
        </Link>
      </p>
    </div>
  );
}
