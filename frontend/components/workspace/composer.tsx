"use client";

import { useCallback, useEffect, useId, useRef, useState, type KeyboardEvent, type RefObject } from "react";
import { AlertTriangle, ArrowUp, Loader2, Lock, Sparkles, X } from "lucide-react";
import { mlApi } from "@/lib/api";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import { formatMoney } from "@/lib/money";
import {
  extractDraftPriceAndQty,
  MAX_MESSAGE_CHARS,
  replaceDraftPriceWithUnitPrice,
  type Currency,
  type MLOfferCheckResponse,
  type Role,
  type Terms,
} from "@/lib/types";
import { cn } from "@/lib/utils";
import { useSpeechRecognition } from "@/hooks/use-speech-recognition";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { Term } from "@/components/glossary";
import { useHelper } from "@/components/helper/helper-context";
import { useLanguage } from "@/components/language-provider";
import { MicButton, VoiceStatus } from "@/components/voice-input";

export { extractDraftPriceAndQty };

const OFFER_CHECK_DEBOUNCE_MS = 450;

export function Composer({
  draft,
  setDraft,
  inputRef,
  prefill,
  closed,
  closedNote,
  sending,
  onSubmit,
  agentOffer,
  currency,
  quantity,
  scenarioId: scenarioIdProp,
  userRole: userRoleProp,
  turnNumber: turnNumberProp,
  unit: unitProp,
}: {
  draft: string;
  setDraft: (v: string | ((prev: string) => string)) => void;
  inputRef: RefObject<HTMLTextAreaElement | null>;
  /** Replace the draft and focus the input (quick replies, the Guide). Never sends. */
  prefill: (text: string) => void;
  closed: boolean;
  closedNote: string;
  sending: boolean;
  onSubmit: (text: string) => void;
  /** The agent's standing offer, if any. Drives the "I accept" quick reply. */
  agentOffer: Terms | null;
  currency: Currency;
  /** Quantity on the table, used to prefill a counter-offer. */
  quantity: number | null;
  scenarioId?: string;
  userRole?: Role;
  turnNumber?: number;
  unit?: string;
}) {
  const { language, t, meta } = useLanguage();
  const { session } = useHelper();
  const ids = { input: useId(), help: useId(), count: useId() };
  const appendVoice = useCallback(
    (text: string) => {
      // Voice lands in the draft for review. It is never sent automatically.
      setDraft((d) => `${d}${d && !d.endsWith(" ") ? " " : ""}${text}`.slice(0, MAX_MESSAGE_CHARS));
      inputRef.current?.focus();
    },
    [inputRef, setDraft],
  );
  const speech = useSpeechRecognition(appendVoice, meta.sttLangs);
  const { cancel: cancelSpeech } = speech;

  useEffect(() => {
    if (closed) cancelSpeech();
  }, [closed, cancelSpeech]);

  // Live non-blocking ML price-sanity & deal-probability guardrail (public features only)
  const scenarioId = scenarioIdProp ?? session?.scenario.id ?? null;
  const userRole: Role | null =
    userRoleProp ?? (session ? (session.agent_role === "buyer" ? "seller" : "buyer") : null);
  const turnNumber = turnNumberProp ?? session?.turn ?? 1;
  const unitLabel = unitProp ?? agentOffer?.unit ?? session?.scenario.unit ?? "unit";
  const defaultQty = quantity ?? agentOffer?.quantity ?? 10;

  const parsedDraft =
    !closed && !sending && scenarioId && userRole ? extractDraftPriceAndQty(draft, defaultQty) : null;
  const parsedPrice = parsedDraft?.price ?? null;
  const parsedQty = parsedDraft?.quantity ?? null;
  const guardKey =
    parsedPrice !== null && parsedQty !== null && scenarioId && userRole
      ? `${scenarioId}|${userRole}|${turnNumber}|${parsedPrice}|${parsedQty}|${language}`
      : null;

  const [guardState, setGuardState] = useState<{
    key: string;
    matchedPrice: string;
    result: MLOfferCheckResponse;
  } | null>(null);
  const [dismissedKey, setDismissedKey] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const reqSeqRef = useRef(0);

  useEffect(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    if (!guardKey || !scenarioId || !userRole || parsedPrice === null || parsedQty === null) {
      return;
    }

    const seq = ++reqSeqRef.current;
    const timer = setTimeout(() => {
      const controller = new AbortController();
      abortRef.current = controller;
      void mlApi
        .checkOffer(
          {
            scenario_id: scenarioId,
            proposed_unit_price: parsedPrice,
            quantity: parsedQty,
            role: userRole,
            turn_number: turnNumber,
            language,
          },
          { signal: controller.signal },
        )
        .then((result) => {
          if (reqSeqRef.current === seq && !controller.signal.aborted) {
            setGuardState({ key: guardKey, matchedPrice: parsedPrice, result });
          }
        })
        .catch(() => {
          // Non-blocking advisory guardrail: ignore abort, network, or rate-limit errors silently.
        });
    }, OFFER_CHECK_DEBOUNCE_MS);

    return () => {
      clearTimeout(timer);
      abortRef.current?.abort();
      abortRef.current = null;
    };
  }, [guardKey, language, parsedPrice, parsedQty, scenarioId, turnNumber, userRole]);

  const activeGuard = guardKey && guardState && guardState.key === guardKey ? guardState : null;
  const showAnomaly = Boolean(activeGuard && activeGuard.result.is_anomaly && dismissedKey !== guardKey);
  const showDealPill = Boolean(activeGuard && !activeGuard.result.is_anomaly);

  const len = draft.length;
  const over = len > MAX_MESSAGE_CHARS;
  const near = len > MAX_MESSAGE_CHARS * 0.9;
  const empty = draft.trim().length === 0;
  const blocked = closed || sending;

  function submit() {
    if (blocked || empty || over) return;
    abortRef.current?.abort();
    abortRef.current = null;
    if (speech.state.status !== "idle") speech.stop();
    onSubmit(draft);
  }

  function applySuggestedUnitPrice() {
    if (!activeGuard?.result.suggested_unit_price) return;
    const rewritten = replaceDraftPriceWithUnitPrice(
      draft,
      activeGuard.matchedPrice,
      activeGuard.result.suggested_unit_price,
    );
    prefill(rewritten);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  }

  if (closed) {
    return (
      <div className="shrink-0 border-t bg-background px-4 py-4 sm:px-6">
        <p className="mx-auto flex max-w-3xl items-start gap-2.5 text-sm">
          <Lock className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
          <span>
            <span className="font-medium">{t.composer.closedTitle}</span>{" "}
            <span className="text-muted-foreground">{closedNote}</span>
          </span>
        </p>
      </div>
    );
  }

  const chip = "rounded-full max-sm:h-11";
  const counterText =
    quantity !== null
      ? formatTemplate(t.composer.counterPrefillQty, { quantity, currency })
      : formatTemplate(t.composer.counterPrefillNoQty, { currency });

  const postureLabel = activeGuard
    ? activeGuard.result.posture === "strong"
      ? t.offerGuard.postureStrong
      : activeGuard.result.posture === "balanced"
        ? t.offerGuard.postureBalanced
        : t.offerGuard.postureRisky
    : "";

  const dealPct = activeGuard ? Math.round(activeGuard.result.deal_probability * 100) : 0;

  return (
    <div className="shrink-0 border-t bg-background px-4 pt-3 pb-4 sm:px-6">
      <div className="mx-auto max-w-3xl">
        <div className="mb-2 flex flex-wrap items-center gap-2" role="group" aria-label={t.composer.quickRepliesAria}>
          {agentOffer && (
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className={chip}
                  disabled={sending}
                  onClick={() => prefill(t.composer.acceptPrefill)}
                >
                  {t.composer.acceptLabel}
                </Button>
              </TooltipTrigger>
              <TooltipContent className="max-w-64">
                {formatTemplate(t.composer.acceptTooltip, {
                  unitPrice: formatMoney(agentOffer.unit_price, agentOffer.currency),
                  unit: agentOffer.unit,
                  quantity: agentOffer.quantity,
                  total: formatMoney(agentOffer.total, agentOffer.currency),
                })}
              </TooltipContent>
            </Tooltip>
          )}
          <Button type="button" variant="outline" size="sm" className={chip} disabled={sending} onClick={() => prefill(counterText)}>
            {t.composer.counterLabel}
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className={cn(chip, "text-muted-foreground")}
            disabled={sending}
            onClick={() => prefill(t.composer.walkAwayPrefill)}
          >
            {t.composer.walkAwayLabel}
          </Button>

          {showDealPill && activeGuard && (
            <span
              role="status"
              aria-live="polite"
              title={t.offerGuard.advisoryNote}
              className={cn(
                "tnum ml-auto inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium",
                activeGuard.result.posture === "strong"
                  ? "border-deal-text/30 bg-deal-wash text-deal-text"
                  : activeGuard.result.posture === "balanced"
                    ? "border-primary/25 bg-accent/60 text-accent-foreground"
                    : "border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300",
              )}
            >
              <Sparkles className="size-3 shrink-0" aria-hidden />
              {formatTemplate(t.offerGuard.dealChance, { pct: dealPct, posture: postureLabel })}
            </span>
          )}
        </div>

        {showAnomaly && activeGuard && (
          <div
            role="status"
            aria-live="polite"
            className={cn(
              "mb-2 flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-xs sm:text-sm",
              activeGuard.result.anomaly_severity === "extreme"
                ? "border-destructive/40 bg-destructive/8 text-foreground"
                : "border-amber-500/40 bg-amber-500/10 text-foreground",
            )}
          >
            <AlertTriangle
              className={cn(
                "mt-0.5 size-4 shrink-0",
                activeGuard.result.anomaly_severity === "extreme"
                  ? "text-destructive"
                  : "text-amber-600 dark:text-amber-400",
              )}
              aria-hidden
            />
            <div className="min-w-0 flex-1">
              <p className="font-medium">
                {activeGuard.result.suspected_total_confusion
                  ? t.offerGuard.totalConfusionTitle
                  : t.offerGuard.anomalyTitle}
              </p>
              <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">
                {activeGuard.result.advisory_message}
              </p>
              {activeGuard.result.suggested_unit_price && (
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    size="xs"
                    variant="secondary"
                    onClick={applySuggestedUnitPrice}
                    className="tnum font-medium"
                  >
                    {formatTemplate(t.offerGuard.useSuggestedPrice, {
                      price: formatMoney(activeGuard.result.suggested_unit_price, activeGuard.result.currency),
                      unit: unitLabel,
                    })}
                  </Button>
                </div>
              )}
            </div>
            <Button
              type="button"
              size="icon-xs"
              variant="ghost"
              aria-label={t.offerGuard.dismissAlert}
              onClick={() => setDismissedKey(guardKey)}
              className="shrink-0 text-muted-foreground hover:text-foreground"
            >
              <X className="size-3.5" aria-hidden />
            </Button>
          </div>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
          className={cn(
            "flex items-end gap-1.5 rounded-xl border bg-card p-1.5 shadow-xs transition-colors focus-within:border-ring",
            over && "border-destructive focus-within:border-destructive",
          )}
        >
          <label htmlFor={ids.input} className="sr-only">
            {t.composer.inputLabel}
          </label>
          <Textarea
            ref={inputRef}
            id={ids.input}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={onKeyDown}
            rows={2}
            maxLength={MAX_MESSAGE_CHARS}
            aria-describedby={`${ids.help} ${ids.count}`}
            aria-invalid={over || undefined}
            placeholder={t.composer.placeholder}
            className="max-h-48 min-h-14 flex-1 resize-none border-0 bg-transparent px-2.5 py-2 text-base shadow-none focus-visible:ring-0 focus-visible:outline-none dark:bg-transparent"
          />
          <MicButton speech={speech} disabled={sending} />
          <Button
            type="submit"
            size="icon"
            aria-label={sending ? t.composer.sendingAria : t.composer.sendAria}
            disabled={blocked || empty || over}
            className="rounded-full max-sm:size-11"
          >
            {sending ? <Loader2 className="animate-spin" aria-hidden /> : <ArrowUp aria-hidden />}
          </Button>
        </form>
        <VoiceStatus speech={speech} />
        <div className="mt-1.5 flex items-baseline gap-3 px-1 text-xs text-muted-foreground">
          <p id={ids.help}>
            <span className="hidden sm:inline">{t.composer.enterHint}</span>
            {t.composer.bindingHintBefore}
            <Term k="binding">{t.composer.bindingHintWord}</Term>
            {t.composer.bindingHintAfter}
          </p>
          <p
            id={ids.count}
            className={cn("tnum ml-auto", over ? "font-medium text-destructive" : near ? "font-medium text-foreground" : "")}
            aria-live={near ? "polite" : "off"}
          >
            {near ? (
              formatTemplate(t.composer.charCount, { count: len, max: MAX_MESSAGE_CHARS })
            ) : (
              <span className="sr-only">{formatTemplate(t.composer.charCountSr, { count: len, max: MAX_MESSAGE_CHARS })}</span>
            )}
          </p>
        </div>
      </div>
    </div>
  );
}
