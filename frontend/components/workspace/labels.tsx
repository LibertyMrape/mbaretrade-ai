"use client";

import type { Transport } from "@/lib/api";
import type { Dictionary } from "@/lib/i18n/types";
import type { ActionType, EngineMode, Role } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useLanguage } from "@/components/language-provider";

export function opponentRole(agentRole: Role): Role {
  return agentRole === "buyer" ? "seller" : "buyer";
}

/** The verb a trader uses for a price from this side: sellers ask, buyers offer. */
export function priceVerb(role: Role): string {
  return role === "seller" ? "asks" : "offers";
}

/** "You buy" / "You sell" from the agent's role (English default for plain-text exports). */
export function yourSideLabel(agentRole: Role): string {
  return agentRole === "seller" ? "You buy" : "You sell";
}

export function localizedYourSideLabel(agentRole: Role, t: Dictionary): string {
  return agentRole === "seller" ? t.common.youBuy : t.common.youSell;
}

export function localizedRole(role: Role, t: Dictionary): string {
  return role === "buyer" ? t.common.buyer : t.common.seller;
}

export const actionLabel: Record<ActionType, string> = {
  COUNTEROFFER: "Counter-offer",
  ACCEPT: "Accepted",
  REJECT: "Turned it down",
  REQUEST_CLARIFICATION: "Needs your reply",
};

export function localizedActionLabel(action: ActionType, t: Dictionary): string {
  switch (action) {
    case "COUNTEROFFER":
      return t.timeline.actionCounteroffer;
    case "ACCEPT":
      return t.timeline.actionAccept;
    case "REJECT":
      return t.timeline.actionReject;
    case "REQUEST_CLARIFICATION":
      return t.timeline.actionClarification;
  }
}

/**
 * Honest engine indicator. The transport wins: if the browser is running the in-browser
 * mock, no server mode is claimed, even if a session reports "live".
 */
export function ModeIndicator({ transport, mode }: { transport: Transport | null; mode: EngineMode | null }) {
  const { t } = useLanguage();
  const m = t.modeIndicator;
  let text: string;
  let detail: string;
  let tone: "live" | "mock" | "demo" | "unknown";
  if (!transport) {
    text = m.connecting;
    detail = m.connectingDetail;
    tone = "unknown";
  } else if (transport.kind === "mock") {
    text = m.demo;
    detail = m.demoDetail;
    tone = "demo";
  } else if (mode === "live") {
    text = m.live;
    detail = m.liveDetail;
    tone = "live";
  } else if (mode === "mock") {
    text = m.scripted;
    detail = m.scriptedDetail;
    tone = "mock";
  } else {
    text = m.connected;
    detail = m.connectedDetail;
    tone = "unknown";
  }
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Badge
          variant="outline"
          tabIndex={0}
          className={cn(
            "h-7 cursor-default gap-1.5 rounded-full px-2.5 text-xs font-medium",
            tone === "mock" && "border-dashed",
            tone === "demo" && "border-dashed border-destructive/60 text-destructive",
          )}
        >
          <span
            aria-hidden
            className={cn(
              "size-2 rounded-full",
              tone === "live" && "bg-deal",
              tone === "mock" && "bg-you",
              tone === "demo" && "bg-destructive",
              tone === "unknown" && "bg-muted-foreground/50",
            )}
          />
          {tone === "demo" ? (
            <>
              <span className="max-sm:hidden">{text}</span>
              <span className="sm:hidden">{m.demoShort}</span>
            </>
          ) : (
            text
          )}
          <span className="sr-only">. {detail}</span>
        </Badge>
      </TooltipTrigger>
      <TooltipContent className="max-w-64">{detail}</TooltipContent>
    </Tooltip>
  );
}
