"use client";

import { Download, Loader2, LogOut, Trash2 } from "lucide-react";
import { useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { toast } from "sonner";
import { useFocusAlert } from "@/hooks/use-focus-alert";
import { authApi } from "@/lib/api";
import { broadcastAuth } from "@/lib/auth/client-state";
import { passwordMeetsPolicy } from "@/lib/auth/password-policy";
import { asApiError } from "@/lib/errors";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PlatformShell } from "@/components/platform-shell";
import { useAuth } from "./auth-gate";
import { describedBy, Field } from "./field";
import { FormAlert } from "./form-alert";
import { PasswordInput } from "./password-input";
import { PasswordRequirements } from "./password-requirements";
import { Avatar } from "./user-menu";

const memberSince = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric" });

export function AccountPage() {
  const { me } = useAuth();
  const { user } = me;
  const created = new Date(user.created_at);
  return (
    <PlatformShell>
      <div className="mx-auto w-full max-w-3xl space-y-6">
        <div className="border-b border-border/70 pb-5">
          <h1 className="text-2xl font-semibold tracking-tight">Account</h1>
          <p className="mt-1 text-sm text-muted-foreground">Manage your profile, password, data export, and active sessions.</p>
        </div>

        <section aria-labelledby="profile-h" className="flex items-center gap-4 rounded-xl border border-border/80 bg-card p-5">
          <Avatar name={user.display_name} email={user.email} className="size-14 text-lg" />
          <div className="min-w-0">
            <h2 id="profile-h" className="truncate text-lg font-semibold">
              {user.display_name}
            </h2>
            <p className="truncate text-sm text-muted-foreground">{user.email}</p>
            <p className="mt-1 text-xs text-muted-foreground">
              Member since{" "}
              <time dateTime={user.created_at}>
                {Number.isNaN(created.getTime()) ? user.created_at : memberSince.format(created)}
              </time>
            </p>
          </div>
        </section>

        <Section id="password" title="Change password" description="Changing it signs you out on every other device.">
          <ChangePasswordForm email={user.email} />
        </Section>

        <Section id="data" title="Your data" description="Download your profile and negotiations as a JSON file.">
          <ExportButton />
        </Section>

        <Section id="sessions" title="Devices" description="Signed in somewhere you no longer use? End every session.">
          <SignOutAllButton />
        </Section>

        <Section
          id="danger"
          title="Delete account"
          description="Permanently deletes your account and your negotiations. This cannot be undone."
          danger
        >
          <DeleteAccountButton />
        </Section>
      </div>
    </PlatformShell>
  );
}

function Section({
  id,
  title,
  description,
  danger,
  children,
}: {
  id: string;
  title: string;
  description: string;
  danger?: boolean;
  children: ReactNode;
}) {
  return (
    <section
      aria-labelledby={`${id}-h`}
      className={
        danger
          ? "mt-10 rounded-xl border border-destructive/40 p-5"
          : "mt-10 grid gap-5 border-t pt-8 sm:grid-cols-[minmax(0,13rem)_minmax(0,1fr)] sm:gap-8"
      }
    >
      <div className={danger ? "mb-4" : undefined}>
        <h2 id={`${id}-h`} className={danger ? "font-semibold text-destructive" : "font-semibold"}>
          {title}
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">{description}</p>
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

// ---------------------------------------------------------------------------

type PwFields = "current" | "next" | "confirm";

function ChangePasswordForm({ email }: { email: string }) {
  const { refresh } = useAuth();
  const uid = useId();
  const ids = {
    current_password: `${uid}-current`,
    account_new_password: `${uid}-new`,
    account_confirm_password: `${uid}-confirm`,
  };
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<Partial<Record<PwFields, string>>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [alertRef, focusAlert] = useFocusAlert();

  const fail = (errs: Partial<Record<PwFields, string>>) => {
    setErrors(errs);
    const first = (["current", "next", "confirm"] as const).find((f) => errs[f]);
    const target = { current: ids.current_password, next: ids.account_new_password, confirm: ids.account_confirm_password };
    if (first) document.getElementById(target[first])?.focus();
  };

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    setFormError(null);
    const errs: Partial<Record<PwFields, string>> = {};
    if (!current) errs.current = "Enter your current password.";
    if (!next) errs.next = "Choose a new password.";
    else if (!passwordMeetsPolicy(next, email)) errs.next = "Your new password does not meet the requirements below.";
    if (!confirm) errs.confirm = "Enter the new password again.";
    else if (confirm !== next) errs.confirm = "The passwords do not match.";
    if (Object.keys(errs).length) return fail(errs);

    setBusy(true);
    try {
      await authApi.changePassword({ current_password: current, new_password: next });
      setCurrent("");
      setNext("");
      setConfirm("");
      setErrors({});
      toast.success("Password changed", { description: "Other devices were signed out. You stay signed in here." });
      // The session was rotated: re-read it so the idle timer follows the new one.
      await refresh().catch(() => {});
    } catch (raw) {
      const err = asApiError(raw);
      if (err.code === "invalid_credentials") fail({ current: "Your current password is incorrect." });
      else if (err.code === "weak_password") fail({ next: err.detail || "Choose a stronger password." });
      else if (err.isSessionLost) return; // redirecting to /signin
      else {
        setFormError(
          err.isUnreachable ? "We can't reach the MbareTrade server right now. Try again in a moment." : err.detail,
        );
        focusAlert();
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <form noValidate onSubmit={onSubmit} className="grid gap-5">
      {/* Lets password managers attach the new password to the right account. */}
      <input type="email" name="username" autoComplete="username" value={email} readOnly hidden />
      {formError && (
        <FormAlert ref={alertRef} tone="error">
          {formError}
        </FormAlert>
      )}
      <Field id={ids.current_password} label="Current password" error={errors.current}>
        <PasswordInput
          id={ids.current_password}
          autoComplete="current-password"
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
          aria-invalid={errors.current ? true : undefined}
          aria-describedby={describedBy(ids.current_password)}
        />
      </Field>
      <Field id={ids.account_new_password} label="New password" error={errors.next}>
        <PasswordInput
          id={ids.account_new_password}
          autoComplete="new-password"
          value={next}
          onChange={(e) => setNext(e.target.value)}
          aria-invalid={errors.next ? true : undefined}
          aria-describedby={describedBy(ids.account_new_password, `${ids.account_new_password}-rules`)}
        />
        <PasswordRequirements id={`${ids.account_new_password}-rules`} password={next} email={email} />
      </Field>
      <Field id={ids.account_confirm_password} label="Confirm new password" error={errors.confirm}>
        <PasswordInput
          id={ids.account_confirm_password}
          autoComplete="new-password"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          aria-invalid={errors.confirm ? true : undefined}
          aria-describedby={describedBy(ids.account_confirm_password)}
        />
      </Field>
      <div>
        <Button type="submit" disabled={busy} className="max-sm:h-11 max-sm:w-full">
          {busy && <Loader2 className="animate-spin" aria-hidden />}
          {busy ? "Updating…" : "Update password"}
        </Button>
      </div>
    </form>
  );
}

// ---------------------------------------------------------------------------

function ExportButton() {
  const [busy, setBusy] = useState(false);
  return (
    <Button
      variant="outline"
      disabled={busy}
      className="max-sm:h-11 max-sm:w-full"
      onClick={async () => {
        setBusy(true);
        try {
          const data = await authApi.exportData();
          const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = `mbaretrade-export-${new Date().toISOString().slice(0, 10)}.json`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          window.setTimeout(() => URL.revokeObjectURL(url), 1000);
          toast.success("Download started", { description: "Your data was saved as a JSON file." });
        } catch (raw) {
          const err = asApiError(raw);
          if (!err.isSessionLost) toast.error("Could not download your data", { description: err.detail });
        } finally {
          setBusy(false);
        }
      }}
    >
      {busy ? <Loader2 className="animate-spin" aria-hidden /> : <Download aria-hidden />}
      {busy ? "Preparing…" : "Download my data"}
    </Button>
  );
}

function SignOutAllButton() {
  const { leave } = useAuth();
  const [busy, setBusy] = useState(false);
  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        <Button variant="outline" className="max-sm:h-11 max-sm:w-full">
          <LogOut aria-hidden />
          Sign out of all devices
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Sign out of all devices?</AlertDialogTitle>
          <AlertDialogDescription>
            This ends every session for your account, including this one. You will need to sign in again.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel className="max-sm:h-11">Cancel</AlertDialogCancel>
          <Button
            disabled={busy}
            className="max-sm:h-11"
            onClick={async () => {
              setBusy(true);
              try {
                await authApi.signoutAll();
                broadcastAuth({ type: "signed_out" });
                leave("signed_out_all");
              } catch (raw) {
                const err = asApiError(raw);
                setBusy(false);
                if (!err.isSessionLost) toast.error("Could not sign out everywhere", { description: err.detail });
              }
            }}
          >
            {busy && <Loader2 className="animate-spin" aria-hidden />}
            Sign out everywhere
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}

function DeleteAccountButton() {
  const { leave } = useAuth();
  const uid = useId();
  const ids = { delete_password: `${uid}-password`, delete_confirm: `${uid}-confirm` };
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [typed, setTyped] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pwRef = useRef<HTMLInputElement>(null);
  const ready = password.length > 0 && typed === "DELETE";

  const reset = () => {
    setPassword("");
    setTyped("");
    setError(null);
    setBusy(false);
  };

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!ready || busy) return;
    setBusy(true);
    setError(null);
    try {
      await authApi.deleteAccount({ password });
      broadcastAuth({ type: "signed_out" });
      // The toast is shown on /signin (reason=deleted) because this page is about to unload.
      leave("deleted");
    } catch (raw) {
      const err = asApiError(raw);
      setBusy(false);
      if (err.isSessionLost) return;
      setError(err.code === "invalid_credentials" ? "That password is incorrect." : err.detail);
      setPassword("");
      pwRef.current?.focus();
    }
  }

  return (
    <AlertDialog
      open={open}
      onOpenChange={(o) => {
        if (busy) return;
        setOpen(o);
        if (!o) reset();
      }}
    >
      <AlertDialogTrigger asChild>
        <Button variant="destructive" className="max-sm:h-11 max-sm:w-full">
          <Trash2 aria-hidden />
          Delete account
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <AlertDialogHeader>
            <AlertDialogTitle>Delete your account?</AlertDialogTitle>
            <AlertDialogDescription>
              Your account, its sessions and your negotiations are deleted for good. Download your data first if you
              want a copy.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <Field id={ids.delete_password} label="Your password" error={error}>
            <PasswordInput
              ref={pwRef}
              id={ids.delete_password}
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-invalid={error ? true : undefined}
              aria-describedby={describedBy(ids.delete_password)}
            />
          </Field>
          <Field id={ids.delete_confirm} label="Type DELETE to confirm">
            <Input
              id={ids.delete_confirm}
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              autoComplete="off"
              autoCapitalize="characters"
              spellCheck={false}
              aria-describedby={describedBy(ids.delete_confirm)}
              className="max-sm:h-11"
            />
          </Field>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={busy} className="max-sm:h-11">
              Cancel
            </AlertDialogCancel>
            <Button type="submit" variant="destructive" disabled={!ready || busy} className="max-sm:h-11">
              {busy && <Loader2 className="animate-spin" aria-hidden />}
              {busy ? "Deleting…" : "Delete account"}
            </Button>
          </AlertDialogFooter>
        </form>
      </AlertDialogContent>
    </AlertDialog>
  );
}
