"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useId, useState, type FormEvent, type ReactNode } from "react";
import { Loader2 } from "lucide-react";
import { authApi } from "@/lib/api";
import { clearClientState } from "@/lib/auth/client-state";
import {
  displayNameError,
  emailShapeError,
  MAX_PASSWORD_CHARS,
  normaliseEmail,
  passwordMeetsPolicy,
} from "@/lib/auth/password-policy";
import { safeNextPath } from "@/lib/auth/redirect";
import { describeCountdown, formatCountdown } from "@/lib/auth/retry-after";
import { asApiError } from "@/lib/errors";
import { useCountdown } from "@/hooks/use-countdown";
import { useFocusAlert } from "@/hooks/use-focus-alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { describedBy, Field, FieldError } from "./field";
import { FormAlert } from "./form-alert";
import { PasswordInput } from "./password-input";
import { PasswordRequirements } from "./password-requirements";

type Fields = "email" | "name" | "password" | "confirm" | "agree";
type FieldErrors = Partial<Record<Fields, ReactNode>>;
type FormError = { kind: "unavailable" } | { kind: "throttled"; until: number | null } | { kind: "other"; text: string };

const ORDER: Fields[] = ["email", "name", "password", "confirm", "agree"];

/** Wall-clock end of a 429 lockout, or null when the server gave no readable Retry-After. */
function lockoutEnd(retryAfterS: number | null): number | null {
  return retryAfterS ? Date.now() + retryAfterS * 1000 : null;
}

export function SignupForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNextPath(params.get("next"));

  // Unique per instance: Cache Components keeps hidden routes in the DOM (no duplicate ids).
  const uid = useId();
  const ids = {
    email: `${uid}-email`,
    display_name: `${uid}-display-name`,
    new_password: `${uid}-new-password`,
    confirm_password: `${uid}-confirm-password`,
    agree: `${uid}-agree`,
  };
  const fieldId: Record<Fields, string> = {
    email: ids.email,
    name: ids.display_name,
    password: ids.new_password,
    confirm: ids.confirm_password,
    agree: ids.agree,
  };
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [confirmTouched, setConfirmTouched] = useState(false);
  const [agree, setAgree] = useState(false);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<FormError | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [alertRef, focusAlert] = useFocusAlert();

  const throttledUntil = formError?.kind === "throttled" ? formError.until : null;
  const secondsLeft = useCountdown(throttledUntil);
  const locked = throttledUntil !== null && secondsLeft > 0;

  useEffect(() => {
    if (formError?.kind === "throttled" && throttledUntil !== null && secondsLeft === 0) {
      const t = window.setTimeout(() => setFormError(null), 0);
      return () => window.clearTimeout(t);
    }
  }, [formError, throttledUntil, secondsLeft]);

  const signinHref = next !== "/" ? `/signin?next=${encodeURIComponent(next)}` : "/signin";
  const mismatch = confirm.length > 0 && confirm !== password;

  function validate(): FieldErrors {
    const errs: FieldErrors = {};
    const e1 = emailShapeError(email);
    if (e1) errs.email = e1;
    const e2 = displayNameError(name);
    if (e2) errs.name = e2;
    if (!password) errs.password = "Choose a password.";
    else if (!passwordMeetsPolicy(password, email)) errs.password = "Your password does not meet the requirements below.";
    if (!confirm) errs.confirm = "Enter the password again.";
    else if (confirm !== password) errs.confirm = "The passwords do not match.";
    if (!agree) errs.agree = "Agree to the Terms and Privacy notice to create an account.";
    return errs;
  }

  function focusFirst(errs: FieldErrors) {
    const first = ORDER.find((f) => errs[f]);
    if (first) document.getElementById(fieldId[first])?.focus();
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submitting || locked) return;
    const errs = validate();
    setErrors(errs);
    setFormError(null);
    setConfirmTouched(true);
    if (Object.keys(errs).length) return focusFirst(errs);

    setSubmitting(true);
    try {
      await authApi.signup({ email: normaliseEmail(email), display_name: name.trim(), password });
      clearClientState();
      setPassword("");
      setConfirm("");
      router.replace(next);
    } catch (raw) {
      const err = asApiError(raw);
      setSubmitting(false);
      // Field-level server answers first: the server is authoritative on policy.
      if (err.code === "email_taken") {
        const fe: FieldErrors = {
          email: (
            <>
              An account with this email already exists.{" "}
              <Link href={signinHref} className="font-medium underline underline-offset-4">
                Sign in instead
              </Link>
            </>
          ),
        };
        setErrors(fe);
        return focusFirst(fe);
      }
      if (err.code === "weak_password") {
        const fe: FieldErrors = { password: err.detail || "Choose a stronger password." };
        setErrors(fe);
        return focusFirst(fe);
      }
      if (err.isUnreachable || err.status >= 500) setFormError({ kind: "unavailable" });
      else if (err.status === 429 || err.code === "too_many_attempts") {
        setFormError({ kind: "throttled", until: lockoutEnd(err.retryAfterS) });
      } else if (err.code === "signup_disabled") {
        setFormError({ kind: "other", text: "New accounts are not being created right now. Ask the organiser for access." });
      } else if (err.code === "csrf_failed") {
        setFormError({ kind: "other", text: "A security check failed. Reload the page and try again." });
      } else {
        setFormError({ kind: "other", text: err.detail });
      }
      focusAlert();
    }
  }

  const clearError = (f: Fields) => errors[f] && setErrors((x) => ({ ...x, [f]: undefined }));

  return (
    <div className="grid gap-7">
      <div className="grid gap-2">
        <h1 className="text-[1.75rem] leading-tight font-semibold tracking-[-0.02em]">Create your account</h1>
        <p className="text-sm text-muted-foreground">One account for your negotiations with MbareTrade AI.</p>
      </div>

      {formError && (
        <FormAlert
          ref={alertRef}
          tone={formError.kind === "unavailable" ? "offline" : "error"}
          title={formError.kind === "unavailable" ? "Service unavailable" : undefined}
        >
          {formError.kind === "unavailable" && "We can't reach the MbareTrade server right now. Try again in a moment."}
          {formError.kind === "other" && formError.text}
          {formError.kind === "throttled" &&
            (locked ? (
              <>
                Too many sign-up attempts from this network. Try again in{" "}
                <span role="timer" aria-hidden className="font-semibold tabular-nums">
                  {formatCountdown(secondsLeft)}
                </span>
                <span className="sr-only">{describeCountdown(secondsLeft)}</span>.
              </>
            ) : (
              "Too many sign-up attempts from this network. Try again later."
            ))}
        </FormAlert>
      )}

      <form noValidate onSubmit={onSubmit} className="grid gap-5">
        <Field id={ids.email} label="Email" error={errors.email}>
          <Input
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
            onChange={(e) => {
              setEmail(e.target.value);
              clearError("email");
            }}
            aria-invalid={errors.email ? true : undefined}
            aria-describedby={describedBy(ids.email)}
            className="max-sm:h-11"
            autoFocus
          />
        </Field>

        <Field id={ids.display_name} label="Display name" error={errors.name}>
          <Input
            id={ids.display_name}
            name="name"
            autoComplete="name"
            required
            value={name}
            onChange={(e) => {
              setName(e.target.value);
              clearError("name");
            }}
            aria-invalid={errors.name ? true : undefined}
            aria-describedby={describedBy(ids.display_name, `${ids.display_name}-hint`)}
            className="max-sm:h-11"
          />
          <p id={`${ids.display_name}-hint`} className="-mt-0.5 text-xs text-muted-foreground">
            Shown in the app. Up to 60 characters.
          </p>
        </Field>

        <Field id={ids.new_password} label="Password" error={errors.password}>
          <PasswordInput
            id={ids.new_password}
            name="new-password"
            autoComplete="new-password"
            required
            minLength={12}
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
              clearError("password");
            }}
            aria-invalid={errors.password ? true : undefined}
            aria-describedby={describedBy(ids.new_password, `${ids.new_password}-rules`)}
          />
          <PasswordRequirements id={`${ids.new_password}-rules`} password={password} email={email} />
          {password.length > MAX_PASSWORD_CHARS && (
            <p className="text-xs text-destructive">That is longer than {MAX_PASSWORD_CHARS} characters.</p>
          )}
        </Field>

        <Field
          id={ids.confirm_password}
          label="Confirm password"
          error={errors.confirm ?? (confirmTouched && mismatch ? "The passwords do not match." : undefined)}
        >
          <PasswordInput
            id={ids.confirm_password}
            name="confirm-password"
            autoComplete="new-password"
            required
            value={confirm}
            onChange={(e) => {
              setConfirm(e.target.value);
              clearError("confirm");
            }}
            onBlur={() => setConfirmTouched(true)}
            aria-invalid={errors.confirm || (confirmTouched && mismatch) ? true : undefined}
            aria-describedby={describedBy(ids.confirm_password)}
          />
        </Field>

        <div className="grid gap-2">
          <div className="flex items-start gap-3">
            <input
              id={ids.agree}
              type="checkbox"
              required
              checked={agree}
              onChange={(e) => {
                setAgree(e.target.checked);
                clearError("agree");
              }}
              aria-invalid={errors.agree ? true : undefined}
              aria-describedby={describedBy(ids.agree)}
              className="mt-0.5 size-4 shrink-0 cursor-pointer rounded-[4px] accent-primary max-sm:size-5"
            />
            <label htmlFor={ids.agree} className="text-sm leading-snug">
              I agree to the{" "}
              <Link href="/terms" target="_blank" className="font-medium underline underline-offset-4 hover:text-primary">
                Terms
              </Link>{" "}
              and{" "}
              <Link href="/privacy" target="_blank" className="font-medium underline underline-offset-4 hover:text-primary">
                Privacy notice
              </Link>
              <span className="sr-only"> (links open in a new tab)</span>
            </label>
          </div>
          <FieldError id={`${ids.agree}-error`}>{errors.agree}</FieldError>
        </div>

        <Button type="submit" size="lg" className="mt-1 h-11 w-full" disabled={submitting || locked}>
          {submitting && <Loader2 className="animate-spin" aria-hidden />}
          {submitting ? "Creating account…" : "Create account"}
        </Button>
      </form>

      <p className="text-center text-sm text-muted-foreground">
        Already have an account?{" "}
        <Link href={signinHref} className="font-medium text-foreground underline underline-offset-4 hover:text-primary">
          Sign in
        </Link>
      </p>
    </div>
  );
}
