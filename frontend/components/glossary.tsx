"use client";

import type { ReactNode } from "react";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { useLanguage } from "./language-provider";

export type GlossaryKey = "zig" | "usd" | "perUnit" | "binding" | "counter" | "walkAway";

/** A word with a dotted underline that explains itself on hover or keyboard focus. */
export function Term({ k, children, className }: { k: GlossaryKey; children: ReactNode; className?: string }) {
  const { t } = useLanguage();
  const definition = t.glossary[k];
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          className={cn(
            "relative cursor-help rounded-sm underline decoration-muted-foreground/60 decoration-dotted underline-offset-[3px] hover:decoration-foreground",
            className,
          )}
        >
          {children}
          <span className="sr-only">. {definition}</span>
        </button>
      </TooltipTrigger>
      <TooltipContent className="max-w-64">{definition}</TooltipContent>
    </Tooltip>
  );
}

export function CurrencyTerm({ currency }: { currency: "USD" | "ZiG" }) {
  return <Term k={currency === "ZiG" ? "zig" : "usd"}>{currency}</Term>;
}
