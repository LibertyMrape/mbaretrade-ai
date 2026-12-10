"use client";

import { Check, Circle, X } from "lucide-react";
import { checkPassword, passwordStrength, STRENGTH_LABEL, type StrengthLevel } from "@/lib/auth/password-policy";
import { cn } from "@/lib/utils";

const BAR_CLASS: Record<StrengthLevel, string> = {
  0: "bg-muted-foreground/40",
  1: "bg-destructive",
  2: "bg-amber-500 dark:bg-amber-400",
  3: "bg-primary dark:bg-deal",
  4: "bg-deal-text dark:bg-deal",
};

/**
 * Live requirements (the rules the server enforces) and an advisory strength meter.
 * The meter never blocks: only the checklist mirrors policy, and the server has the final say.
 */
export function PasswordRequirements({ id, password, email }: { id: string; password: string; email: string }) {
  const checks = checkPassword(password, email);
  const level = passwordStrength(password, email);
  const started = password.length > 0;
  return (
    <div id={id} className="grid gap-2.5">
      <div className="flex items-center gap-3" aria-hidden={!started}>
        <div className="grid flex-1 grid-cols-4 gap-1">
          {[1, 2, 3, 4].map((i) => (
            <span
              key={i}
              className={cn(
                "h-1 rounded-full transition-colors",
                started && level >= i ? BAR_CLASS[level] : "bg-muted",
                started && level === 0 && i === 1 && BAR_CLASS[0],
              )}
            />
          ))}
        </div>
        <p className="w-16 text-right text-xs font-medium text-muted-foreground tabular-nums">
          {started ? STRENGTH_LABEL[level] : ""}
        </p>
      </div>
      <p className="sr-only" aria-live="polite">
        {started ? `Password strength: ${STRENGTH_LABEL[level]}.` : ""}
      </p>
      <ul className="grid gap-1 text-xs" aria-label="Password requirements">
        {checks.map((c) => {
          const state = !c.applicable ? "pending" : c.ok ? "ok" : "fail";
          return (
            <li
              key={c.id}
              className={cn(
                "flex items-center gap-2",
                state === "ok" && "text-deal-text",
                state === "fail" && "text-destructive",
                state === "pending" && "text-muted-foreground",
              )}
            >
              {state === "ok" ? (
                <Check className="size-3.5 shrink-0" aria-hidden />
              ) : state === "fail" ? (
                <X className="size-3.5 shrink-0" aria-hidden />
              ) : (
                <Circle className="size-3 shrink-0" aria-hidden />
              )}
              <span>
                {c.label}
                <span className="sr-only">{state === "ok" ? " (met)" : state === "fail" ? " (not met)" : ""}</span>
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
