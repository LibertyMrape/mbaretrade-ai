"use client";

import { CircleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { Label } from "@/components/ui/label";

/**
 * Label + control + inline error. The error slot is always in the DOM with aria-live, so a
 * new error is announced; the control should point at `${id}-error` via aria-describedby.
 */
export function Field({
  id,
  label,
  error,
  aside,
  children,
  className,
}: {
  id: string;
  label: string;
  error?: ReactNode;
  /** Right side of the label row, e.g. a "Forgot?" link or a counter. */
  aside?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("grid gap-2", className)}>
      <div className="flex items-center justify-between gap-2">
        <Label htmlFor={id}>{label}</Label>
        {aside}
      </div>
      {children}
      <FieldError id={`${id}-error`}>{error}</FieldError>
    </div>
  );
}

export function FieldError({ id, children }: { id: string; children?: ReactNode }) {
  return (
    <div id={id} aria-live="polite" className="empty:hidden">
      {children ? (
        <p className="flex items-start gap-1.5 text-sm text-destructive">
          <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>{children}</span>
        </p>
      ) : null}
    </div>
  );
}

/** aria-describedby for a control: its error slot plus any extra ids. */
export function describedBy(id: string, ...extra: (string | false | null | undefined)[]): string {
  return [`${id}-error`, ...extra.filter(Boolean)].join(" ");
}
