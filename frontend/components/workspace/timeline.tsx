"use client";

import { useCallback, useEffect, useRef } from "react";
import { CircleAlert, MessageCircleQuestion, Volume2, VolumeX } from "lucide-react";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import { termsSentence } from "@/lib/money";
import type { Language, Role, Status, TranscriptEntry } from "@/lib/types";
import { clockUtc, cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { useLanguage } from "@/components/language-provider";
import { useViewMode } from "@/components/view-mode";
import { localizedActionLabel, localizedRole, opponentRole } from "./labels";

export interface PendingMessage {
  id: string;
  text: string;
  state: "sending" | "failed";
}

export function Timeline({
  transcript,
  agentRole,
  status,
  pending,
  latency,
}: {
  transcript: TranscriptEntry[];
  agentRole: Role;
  status: Status;
  pending: PendingMessage | null;
  /** Client-measured round trip per opponent message_id (ms). */
  latency: Record<string, number>;
}) {
  const { mode } = useViewMode();
  const { language, t, autoRead, tts, isMicActive } = useLanguage();
  const { speak: speakTts, supported: ttsSupported } = tts;
  const detailed = mode === "detailed";
  const endRef = useRef<HTMLDivElement>(null);
  const count = transcript.length;
  const pendingState = pending?.state;

  const lastAgent = [...transcript].reverse().find((e) => e.speaker === "agent");
  const lastAgentId = lastAgent?.message_id ?? null;
  const lastAgentText = lastAgent?.text ?? null;
  // On initial mount, avoid replaying old history from a resumed multi-turn session,
  // while still reading a brand-new 1-turn opening message if Auto-read is already enabled.
  const seenAgentIdRef = useRef<string | null>(transcript.length > 1 ? lastAgentId : null);
  const entryLangsRef = useRef<Map<string, Language>>(new Map());

  useEffect(() => {
    for (const entry of transcript) {
      if (!entryLangsRef.current.has(entry.message_id)) {
        entryLangsRef.current.set(entry.message_id, language);
      }
    }
  }, [transcript, language]);

  const getEntryLanguage = useCallback(
    (messageId: string): Language => entryLangsRef.current.get(messageId) ?? language,
    [language],
  );

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [count, pendingState, status]);

  useEffect(() => {
    if (!lastAgentId || !lastAgentText) return;
    if (seenAgentIdRef.current === lastAgentId) return;
    seenAgentIdRef.current = lastAgentId;
    if (autoRead && ttsSupported && !isMicActive()) {
      const msgLang = entryLangsRef.current.get(lastAgentId) ?? language;
      speakTts(`msg-${lastAgentId}`, lastAgentText, msgLang);
    }
  }, [autoRead, isMicActive, language, lastAgentId, lastAgentText, speakTts, ttsSupported]);

  // A pending message whose id is already in the transcript has been delivered.
  const showPending = pending && !transcript.some((e) => e.message_id === pending.id) ? pending : null;
  const last = transcript.at(-1);

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-5 px-4 py-6 sm:px-6">
      {count === 0 && !showPending && (
        <div className="rounded-xl border border-dashed px-5 py-6 text-center">
          <p className="font-medium">
            {formatTemplate(t.timeline.youOpenTitle, { role: localizedRole(opponentRole(agentRole), t) })}
          </p>
          <p className="mt-1 text-sm text-muted-foreground">{t.timeline.youOpenHint}</p>
        </div>
      )}

      <ol className="flex flex-col gap-5" aria-label={t.timeline.conversationAria}>
        {transcript.map((e, i) => {
          const prev = transcript[i - 1];
          const ms = e.speaker === "agent" && prev?.speaker === "opponent" ? latency[prev.message_id] : undefined;
          return (
            <Entry
              key={e.message_id}
              entry={e}
              turn={i + 1}
              detailed={detailed}
              latencyMs={ms}
              awaitingReply={status === "active" && e === last && e.action === "REQUEST_CLARIFICATION" && !showPending}
              getEntryLanguage={getEntryLanguage}
            />
          );
        })}
        {showPending && (
          <li className="flex flex-col items-end gap-1">
            <div
              className={cn(
                "max-w-[85%] rounded-2xl rounded-br-md px-4 py-2.5 sm:max-w-[75%]",
                showPending.state === "failed" ? "border border-destructive/50 bg-destructive/5" : "bg-you/12 opacity-70",
              )}
            >
              <p className="whitespace-pre-wrap break-words">{showPending.text}</p>
            </div>
            <p
              className={cn(
                "flex items-center gap-1 text-xs",
                showPending.state === "failed" ? "text-destructive" : "text-muted-foreground",
              )}
            >
              {showPending.state === "failed" && <CircleAlert className="size-3.5" aria-hidden />}
              {showPending.state === "sending" ? t.timeline.sending : t.timeline.notSentYet}
            </p>
          </li>
        )}
        {pending?.state === "sending" && (
          <li className="flex items-center gap-2" role="status" aria-label={t.timeline.agentReplying}>
            <span className="flex items-center gap-1 rounded-2xl rounded-bl-md bg-muted px-4 py-3" aria-hidden>
              {["0ms", "150ms", "300ms"].map((d) => (
                <span
                  key={d}
                  className="size-1.5 animate-bounce rounded-full bg-muted-foreground/70"
                  style={{ animationDelay: d }}
                />
              ))}
            </span>
            <span className="text-xs text-muted-foreground">{t.timeline.agentReplying}</span>
          </li>
        )}
      </ol>

      {/* Announce only the latest agent reply to screen readers. */}
      <div className="sr-only" aria-live="polite" aria-atomic="true">
        {lastAgent
          ? `${t.common.agent}${lastAgent.action ? `, ${localizedActionLabel(lastAgent.action, t)}` : ""}: ${lastAgent.text}${
              lastAgent.terms ? formatTemplate(t.timeline.screenReaderTerms, { terms: termsSentence(lastAgent.terms, language) }) : ""
            }`
          : ""}
      </div>
      <div ref={endRef} />
    </div>
  );
}

function Entry({
  entry,
  turn,
  detailed,
  latencyMs,
  awaitingReply,
  getEntryLanguage,
}: {
  entry: TranscriptEntry;
  turn: number;
  detailed: boolean;
  latencyMs: number | undefined;
  awaitingReply: boolean;
  getEntryLanguage: (messageId: string) => Language;
}) {
  const { language, t, tts } = useLanguage();
  const isAgent = entry.speaker === "agent";
  const asks = isAgent && entry.action === "REQUEST_CLARIFICATION";
  const accepted = isAgent && entry.action === "ACCEPT";
  // Simple view: terms only on the agreed message. Detailed: every message with terms.
  const showTerms = entry.terms && (detailed || accepted);
  const speechId = `msg-${entry.message_id}`;
  const speaking = tts.speakingId === speechId;

  return (
    <li className={cn("flex flex-col gap-1.5", isAgent ? "items-start" : "items-end")}>
      <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 px-1 text-xs text-muted-foreground">
        <span className={cn("font-medium", isAgent ? "text-agent" : "text-you")}>
          {isAgent ? t.common.agent : t.common.you}
        </span>
        {isAgent && entry.action && (detailed || entry.action !== "COUNTEROFFER") && (
          <span className={cn("font-medium", accepted ? "text-deal-text" : asks ? "text-foreground" : "")}>
            {detailed ? <code className="font-mono text-[11px]">{entry.action}</code> : localizedActionLabel(entry.action, t)}
          </span>
        )}
        <span className="tnum">
          {detailed && formatTemplate(t.timeline.turnLabel, { turn })}
          <time dateTime={entry.at}>{clockUtc(entry.at).slice(0, detailed ? 8 : 5)} UTC</time>
        </span>
        {detailed && latencyMs !== undefined && (
          <span className="tnum" title={t.timeline.repliedInTitle}>
            {formatTemplate(t.timeline.repliedIn, { seconds: (latencyMs / 1000).toFixed(1) })}
          </span>
        )}
      </p>
      <div
        className={cn(
          "max-w-[85%] px-4 py-2.5 sm:max-w-[75%]",
          isAgent ? "rounded-2xl rounded-bl-md border bg-card" : "rounded-2xl rounded-br-md bg-you/12",
          asks && "border-dashed border-agent/50 bg-accent/60",
          accepted && "border-deal-text/40",
        )}
      >
        {/* Opponent and agent text is untrusted: rendered as plain text only. */}
        <p className="whitespace-pre-wrap break-words">{entry.text}</p>
        {showTerms && (
          <p className="tnum mt-2 border-t pt-2 text-sm text-muted-foreground">
            {isAgent
              ? accepted
                ? t.timeline.agreedPrefix
                : t.timeline.onTheTablePrefix
              : t.timeline.agentReadAsPrefix}
            <span className="font-medium text-foreground">{termsSentence(entry.terms!, language)}</span>
          </p>
        )}
        {isAgent && tts.supported && (
          <div className="mt-1.5 flex items-center">
            <Button
              type="button"
              size="sm"
              variant="ghost"
              aria-pressed={speaking}
              onClick={() => tts.toggle(speechId, entry.text, getEntryLanguage(entry.message_id))}
              className="-ml-2 h-7 px-2 text-xs text-muted-foreground hover:text-foreground max-sm:h-10"
            >
              {speaking ? <VolumeX aria-hidden /> : <Volume2 aria-hidden />}
              {speaking ? t.common.stopReading : t.common.readAloud}
            </Button>
          </div>
        )}
      </div>
      {detailed && (
        <p className="px-1 font-mono text-[11px] text-muted-foreground" title={entry.message_id}>
          id {entry.message_id.slice(0, 8)}
        </p>
      )}
      {awaitingReply && (
        <p className="flex items-center gap-1.5 px-1 text-sm font-medium text-agent">
          <MessageCircleQuestion className="size-4" aria-hidden /> {t.timeline.needsReply}
        </p>
      )}
    </li>
  );
}
