"use client";

import { useCallback, useRef, useState } from "react";
import { Plus } from "lucide-react";
import type { Transport } from "@/lib/api";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import { isAgreed, MAX_MESSAGE_CHARS, type SessionView } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useHelperBridge } from "@/components/helper/helper-context";
import { useLanguage } from "@/components/language-provider";
import { SiteHeader } from "@/components/site-header";
import { StatusBar } from "@/components/status-bar";
import { Composer } from "./composer";
import { ConfirmDealDialog } from "./confirm-deal-dialog";
import { DealReceipt } from "./deal-receipt";
import { localizedYourSideLabel, ModeIndicator } from "./labels";
import { MobileTermsSheet } from "./mobile-terms-sheet";
import { PriceRail } from "./rail/price-rail";
import { SendErrorAlert } from "./send-error-alert";
import { looksLikeAcceptance, standingOffers } from "./session-derived";
import { TermsColumn } from "./terms-column";
import { Timeline } from "./timeline";
import { useNegotiation } from "./use-negotiation";

function OutcomeBadge({ view }: { view: SessionView }) {
  const { t } = useLanguage();
  if (isAgreed(view)) return <Badge className="bg-deal text-deal-foreground">{t.workspace.badgeAgreed}</Badge>;
  if (view.status === "ended_no_deal")
    return (
      <Badge variant="outline" className="border-destructive/50 text-destructive">
        {t.workspace.badgeNoDeal}
      </Badge>
    );
  if (view.status === "agreed") return <Badge variant="outline">{t.workspace.badgeClosed}</Badge>;
  return <Badge variant="secondary">{t.workspace.badgeHaggling}</Badge>;
}

export function Workspace({
  initialView,
  transport,
  onNewSession,
  onSessionLost,
}: {
  initialView: SessionView;
  transport: Transport | null;
  onNewSession: () => void;
  onSessionLost: (reason: string) => void;
}) {
  const { t } = useLanguage();
  const n = useNegotiation(initialView, onSessionLost);
  const { view, setDraft } = n;
  const inputRef = useRef<HTMLTextAreaElement>(null);
  /** Text waiting for the user to confirm a binding acceptance. */
  const [confirming, setConfirming] = useState<string | null>(null);

  const agreed = isAgreed(view) ? view.agreement : null;
  const standing = standingOffers(view);
  const agentOffer = view.status === "active" ? view.current_offers.agent : null;
  const sideLabel = localizedYourSideLabel(view.agent_role, t);

  /** Replace the draft and focus the input. Used by quick replies and the Guide. Never sends. */
  const prefill = useCallback(
    (text: string) => {
      setDraft(text.slice(0, MAX_MESSAGE_CHARS));
      requestAnimationFrame(() => {
        const el = inputRef.current;
        if (!el) return;
        el.focus();
        el.setSelectionRange(el.value.length, el.value.length);
      });
    },
    [setDraft],
  );
  useHelperBridge(view, n.closed ? null : prefill);

  /** Anything that reads as accepting the agent's offer is confirmed first (UX only). */
  const submit = useCallback(
    (text: string) => {
      if (agentOffer && looksLikeAcceptance(text)) setConfirming(text);
      else void n.send(text);
    },
    [agentOffer, n],
  );

  const confirmNewSession = useCallback(() => {
    if (view.status === "active" && view.transcript.length > 0) {
      if (!window.confirm(t.workspace.confirmLeaveActive)) return;
    }
    onNewSession();
  }, [onNewSession, t.workspace.confirmLeaveActive, view.status, view.transcript.length]);

  const closedNote = agreed
    ? t.workspace.closedAgreed
    : view.status === "ended_no_deal"
      ? t.workspace.closedNoDeal
      : t.workspace.closedGeneric;

  const terms = <TermsColumn view={view} onShowReceipt={() => n.setReceiptOpen(true)} />;

  return (
    <div className="flex h-dvh flex-col">
      <SiteHeader
        role={<Badge variant="outline">{sideLabel}</Badge>}
        status={<ModeIndicator transport={transport} mode={view.mode} />}
        action={
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                variant="outline"
                size="sm"
                onClick={confirmNewSession}
                aria-label={t.workspace.newNegotiation}
                className="h-8 rounded-lg text-xs max-sm:size-9"
              >
                <Plus className="size-3.5" aria-hidden />
                <span className="hidden sm:inline">{t.workspace.newNegotiation}</span>
              </Button>
            </TooltipTrigger>
            <TooltipContent className="sm:hidden">{t.workspace.newNegotiation}</TooltipContent>
          </Tooltip>
        }
      />
      <StatusBar stage={view.status} />

      <h1 className="sr-only">
        {formatTemplate(t.workspace.headingSr, {
          item: view.scenario.item.toLowerCase(),
          side: sideLabel.toLowerCase(),
        })}
      </h1>

      <PriceRail view={view} status={<OutcomeBadge view={view} />} />
      <MobileTermsSheet agreed={agreed} agentOffer={standing.agent}>
        {terms}
      </MobileTermsSheet>

      <div className="grid min-h-0 flex-1 lg:grid-cols-[minmax(0,1fr)_24rem] xl:grid-cols-[minmax(0,1fr)_26rem]">
        <section aria-label={t.workspace.conversationAria} className="flex min-h-0 flex-col">
          {n.error && (
            <div className="mx-auto w-full max-w-3xl shrink-0 px-4 pt-4 sm:px-6">
              <SendErrorAlert error={n.error} canRetry={n.pending?.state === "failed"} onRetry={n.retry} />
            </div>
          )}
          <div className="min-h-0 flex-1 overflow-y-auto" tabIndex={0} aria-label={t.workspace.conversationScrollableAria}>
            <Timeline
              transcript={view.transcript}
              agentRole={view.agent_role}
              status={view.status}
              pending={n.pending}
              latency={n.latency}
            />
          </div>
          <Composer
            draft={n.draft}
            setDraft={setDraft}
            inputRef={inputRef}
            prefill={prefill}
            closed={n.closed}
            closedNote={closedNote}
            sending={n.sending}
            onSubmit={submit}
            agentOffer={agentOffer}
            currency={view.scenario.currency}
            quantity={view.current_offers.agent?.quantity ?? view.current_offers.opponent?.quantity ?? null}
          />
        </section>

        <aside aria-label={t.workspace.termsHeading} className="hidden min-h-0 overflow-y-auto border-l bg-background lg:block">
          <h2 className="px-5 pt-6 text-base font-semibold tracking-tight sm:px-6">{t.workspace.termsHeading}</h2>
          {terms}
        </aside>
      </div>

      {agentOffer && (
        <ConfirmDealDialog
          terms={agentOffer}
          message={confirming ?? ""}
          open={confirming !== null}
          onCancel={() => setConfirming(null)}
          onConfirm={() => {
            const text = confirming;
            setConfirming(null);
            if (text) void n.send(text);
          }}
        />
      )}
      {agreed && <DealReceipt view={view} terms={agreed} open={n.receiptOpen} onOpenChange={n.setReceiptOpen} />}
    </div>
  );
}
