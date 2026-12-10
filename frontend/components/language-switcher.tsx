"use client";

import { LANGUAGES, LANGUAGE_META } from "@/lib/i18n/dictionaries";
import type { Language } from "@/lib/i18n/types";
import { cn } from "@/lib/utils";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useLanguage } from "./language-provider";

/**
 * Compact trilingual switcher (EN / SN / ND) with full accessible language names
 * (English, chiShona, isiNdebele). Supports compact header pills and full-name onboarding pills.
 */
export function LanguageSwitcher({
  variant = "compact",
  className,
}: {
  variant?: "compact" | "full";
  className?: string;
}) {
  const { language, setLanguage, t } = useLanguage();

  const control = (
    <ToggleGroup
      type="single"
      size="sm"
      variant="outline"
      value={language}
      onValueChange={(v) => {
        if (v) setLanguage(v as Language);
      }}
      aria-label={t.common.languageLabel}
      className={cn("bg-card", variant === "full" && "grid w-full grid-cols-3", className)}
    >
      {LANGUAGES.map((code) => {
        const meta = LANGUAGE_META[code];
        return (
          <ToggleGroupItem
            key={code}
            value={code}
            aria-label={meta.label}
            title={meta.label}
            className={cn(
              "text-xs data-[state=on]:bg-secondary data-[state=on]:font-semibold data-[state=on]:text-foreground",
              variant === "full" ? "h-9 px-2 max-sm:h-10" : "h-8 px-2 max-sm:h-9 sm:px-2.5",
            )}
          >
            {variant === "full" ? meta.label : meta.shortLabel}
          </ToggleGroupItem>
        );
      })}
    </ToggleGroup>
  );

  if (variant === "full") return control;

  return (
    <Tooltip>
      <TooltipTrigger asChild>{control}</TooltipTrigger>
      <TooltipContent className="max-w-60">{t.common.languageTooltip}</TooltipContent>
    </Tooltip>
  );
}
