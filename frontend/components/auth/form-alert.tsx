"use client";

import { CircleAlert, Info, ServerOff } from "lucide-react";
import { forwardRef, type ReactNode } from "react";
import { cn } from "@/lib/utils";

export type FormAlertTone = "error" | "info" | "offline";

/**
 * Form-level message. Focusable (tabIndex -1) so a failed submit can move focus here; the
 * live region announces it either way.
 */
export const FormAlert = forwardRef<HTMLDivElement, { tone: FormAlertTone; title?: string; children: ReactNode; className?: string }>(
  function FormAlert({ tone, title, children, className }, ref) {
    const Icon = tone === "info" ? Info : tone === "offline" ? ServerOff : CircleAlert;
    return (
      <div
        ref={ref}
        tabIndex={-1}
        role={tone === "info" ? "status" : "alert"}
        className={cn(
          "flex gap-3 rounded-lg border px-3.5 py-3 text-sm outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
          tone === "error" && "border-destructive/40 bg-destructive/5 text-destructive dark:bg-destructive/10",
          tone === "offline" && "border-border bg-muted text-foreground",
          tone === "info" && "border-border bg-accent text-accent-foreground",
          className,
        )}
      >
        <Icon className="mt-0.5 size-4 shrink-0" aria-hidden />
        <div className="grid gap-0.5">
          {title && <p className="font-medium">{title}</p>}
          <div className={cn(title && tone !== "error" && "text-muted-foreground")}>{children}</div>
        </div>
      </div>
    );
  },
);
