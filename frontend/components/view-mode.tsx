"use client";

import { createContext, useContext, type ReactNode } from "react";
import { useStoredState } from "@/hooks/use-stored-state";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { useLanguage } from "./language-provider";

export type ViewMode = "simple" | "detailed";
const MODES = ["simple", "detailed"] as const;

const ViewModeContext = createContext<{ mode: ViewMode; setMode: (m: ViewMode) => void }>({
  mode: "simple",
  setMode: () => {},
});

export function ViewModeProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = useStoredState<ViewMode>("mbaretrade.view", "simple", MODES);
  return <ViewModeContext.Provider value={{ mode, setMode }}>{children}</ViewModeContext.Provider>;
}

export function useViewMode() {
  return useContext(ViewModeContext);
}

/** "Simple" for everyone; "Detailed" adds message IDs, action codes, latency and raw exports. */
export function ViewModeToggle({ className }: { className?: string }) {
  const { mode, setMode } = useViewMode();
  const { t } = useLanguage();
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <ToggleGroup
          type="single"
          size="sm"
          variant="outline"
          value={mode}
          onValueChange={(v) => v && setMode(v as ViewMode)}
          aria-label={t.viewMode.ariaLabel}
          className={cn("bg-card", className)}
        >
          <ToggleGroupItem
            value="simple"
            className="h-8 px-2.5 text-xs data-[state=on]:bg-secondary data-[state=on]:font-semibold data-[state=on]:text-foreground"
          >
            {t.viewMode.simple}
          </ToggleGroupItem>
          <ToggleGroupItem
            value="detailed"
            className="h-8 px-2.5 text-xs data-[state=on]:bg-secondary data-[state=on]:font-semibold data-[state=on]:text-foreground"
          >
            {t.viewMode.detailed}
          </ToggleGroupItem>
        </ToggleGroup>
      </TooltipTrigger>
      <TooltipContent className="max-w-60">{t.viewMode.tooltip}</TooltipContent>
    </Tooltip>
  );
}
