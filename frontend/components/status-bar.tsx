"use client";

import { LifeBuoy, LockKeyhole, LockKeyholeOpen, Volume2, VolumeX } from "lucide-react";
import type { Status } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useHelper } from "./helper/helper-context";
import { useLanguage } from "./language-provider";
import { ProgressSteps } from "./progress-steps";
import { useViewMode } from "./view-mode";

/** One quiet line under the header: where you are, what binds, Voice-over-Text auto-read, and help. */
export function StatusBar({ stage }: { stage: "setup" | Status }) {
  const { setOpen } = useHelper();
  const { mode, setMode } = useViewMode();
  const { t, autoRead, toggleAutoRead, tts } = useLanguage();

  const binding =
    stage === "agreed"
      ? { Icon: LockKeyhole, text: t.statusBar.bindingAgreed, cls: "text-deal-text" }
      : stage === "ended_no_deal"
        ? { Icon: LockKeyholeOpen, text: t.statusBar.bindingNoDeal, cls: "text-destructive" }
        : { Icon: LockKeyholeOpen, text: t.statusBar.bindingNone, cls: "text-muted-foreground" };

  return (
    <div className="flex min-h-10 shrink-0 items-center gap-3 border-b border-border/70 bg-background/60 px-4 py-1 sm:px-6">
      <ProgressSteps stage={stage} />
      <p className={cn("ml-auto hidden items-center gap-1.5 text-xs font-medium sm:flex", binding.cls)} aria-live="polite">
        <binding.Icon className="size-3.5" aria-hidden />
        {binding.text}
      </p>
      <div className="ml-auto flex items-center gap-1.5 sm:ml-0">
        {tts.supported && (
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                variant="ghost"
                size="sm"
                aria-pressed={autoRead}
                aria-label={autoRead ? t.common.autoReadOn : t.common.autoReadOff}
                onClick={toggleAutoRead}
                className={cn(
                  "h-9 text-xs sm:h-7",
                  autoRead ? "bg-secondary text-deal-text" : "text-muted-foreground hover:text-foreground",
                )}
              >
                {autoRead ? <Volume2 className="size-3.5" aria-hidden /> : <VolumeX className="size-3.5" aria-hidden />}
                <span className="lg:hidden">{t.common.autoReadShort}</span>
                <span className="hidden lg:inline">{autoRead ? t.common.autoReadOn : t.common.autoReadOff}</span>
              </Button>
            </TooltipTrigger>
            <TooltipContent className="max-w-64">{t.common.autoReadTooltip}</TooltipContent>
          </Tooltip>
        )}
        <Button
          variant="ghost"
          size="sm"
          aria-pressed={mode === "detailed"}
          onClick={() => setMode(mode === "detailed" ? "simple" : "detailed")}
          className={cn(
            "h-9 text-xs sm:h-7 xl:hidden",
            mode === "detailed" ? "bg-secondary text-foreground" : "text-muted-foreground hover:text-foreground",
          )}
        >
          {t.viewMode.detailed}
        </Button>
        {/* In the status bar on every screen size, so it never floats over content. */}
        <Button variant="outline" size="sm" onClick={() => setOpen(true)} className="h-9 text-xs sm:h-7">
          <LifeBuoy className="size-3.5" aria-hidden /> <span className="lg:hidden">{t.statusBar.helpShort}</span>
          <span className="hidden lg:inline">{t.statusBar.helpFull}</span>
        </Button>
      </div>
    </div>
  );
}
