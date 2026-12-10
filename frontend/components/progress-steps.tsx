"use client";

import { Check, X } from "lucide-react";
import type { Status } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useLanguage } from "./language-provider";

type Stage = "setup" | Status;

/**
 * Where the user is: Pick stall, Haggle, then Deal agreed or No deal.
 * A real sequence, so it is numbered.
 */
export function ProgressSteps({ stage, className }: { stage: Stage; className?: string }) {
  const { t } = useLanguage();
  const step = stage === "setup" ? 0 : stage === "active" ? 1 : 2;
  const last =
    stage === "ended_no_deal"
      ? t.statusBar.stepNoDeal
      : stage === "agreed"
        ? t.statusBar.stepDealAgreed
        : t.statusBar.stepDealOrNoDeal;
  const labels = [t.statusBar.stepPickStall, t.statusBar.stepHaggle, last];
  return (
    <ol className={cn("flex items-center gap-2 text-xs sm:gap-3", className)} aria-label={t.statusBar.progressAria}>
      {labels.map((label, i) => {
        const done = i < step || (i === 2 && step === 2);
        const current = i === step;
        const failed = i === 2 && stage === "ended_no_deal";
        return (
          <li key={i} className="flex items-center gap-2 sm:gap-3" aria-current={current ? "step" : undefined}>
            {i > 0 && <span aria-hidden className={cn("h-px w-4 sm:w-8", i <= step ? "bg-foreground/40" : "bg-border")} />}
            <span className="flex items-center gap-1.5">
              <span
                aria-hidden
                className={cn(
                  "tnum grid size-5 place-items-center rounded-full border text-[11px] font-semibold",
                  failed
                    ? "border-destructive bg-destructive text-white"
                    : done && i === 2
                      ? "border-deal bg-deal text-deal-foreground"
                      : done
                        ? "border-foreground/60 bg-foreground/80 text-background"
                        : current
                          ? "border-primary text-primary"
                          : "text-muted-foreground",
                )}
              >
                {failed ? <X className="size-3" /> : done ? <Check className="size-3" /> : i + 1}
              </span>
              <span
                className={cn(current ? "font-medium text-foreground" : "text-muted-foreground", "max-sm:sr-only")}
              >
                {label}
                {current && <span className="sr-only">{t.statusBar.currentStepSr}</span>}
              </span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}
