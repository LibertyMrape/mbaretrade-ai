"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore, type KeyboardEvent } from "react";
import { ArrowUp, LifeBuoy, Loader2, PenLine, RotateCcw, Volume2, VolumeX } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { asApiError } from "@/lib/errors";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import { MAX_ASSIST_HISTORY, MAX_ASSIST_QUESTION_CHARS, type AssistTurn, type EngineMode, type Language } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useSpeechRecognition } from "@/hooks/use-speech-recognition";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { useLanguage } from "@/components/language-provider";
import { MicButton, VoiceStatus } from "@/components/voice-input";
import { useViewMode } from "@/components/view-mode";
import { looksLikeAcceptance } from "@/components/workspace/session-derived";
import { useHelper } from "./helper-context";

interface GuideTurn extends AssistTurn {
  id: number;
  lang: Language;
  suggestions?: string[];
  draft?: string | null;
  mode?: EngineMode;
}

const subscribeWide = (cb: () => void) => {
  const mq = window.matchMedia("(min-width: 640px)");
  mq.addEventListener("change", cb);
  return () => mq.removeEventListener("change", cb);
};

/** The Guide: a separate helper that explains the app. It never negotiates or sends anything. */
export function HelperSheet() {
  const { open, setOpen, session, canPrefill, prefillComposer } = useHelper();
  const { language, t, meta, autoRead, toggleAutoRead, tts, isMicActive } = useLanguage();
  const wide = useSyncExternalStore(subscribeWide, () => window.matchMedia("(min-width: 640px)").matches, () => true);
  const [turns, setTurns] = useState<GuideTurn[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<{ question: string; detail: string } | null>(null);
  const nextId = useRef(1);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const autoReadRef = useRef(autoRead);
  const languageRef = useRef(language);
  const openRef = useRef(open);

  useEffect(() => {
    autoReadRef.current = autoRead;
    languageRef.current = language;
    openRef.current = open;
  }, [autoRead, language, open]);

  const appendVoice = useCallback((text: string) => {
    setQuestion((q) => `${q}${q && !q.endsWith(" ") ? " " : ""}${text}`.slice(0, MAX_ASSIST_QUESTION_CHARS));
    inputRef.current?.focus();
  }, []);
  const speech = useSpeechRecognition(appendVoice, meta.sttLangs);
  const { cancel: cancelSpeech } = speech;

  useEffect(() => {
    if (!open) cancelSpeech();
  }, [open, cancelSpeech]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [turns.length, busy, failed]);

  function handleOpenChange(nextOpen: boolean) {
    openRef.current = nextOpen;
    if (!nextOpen) {
      cancelSpeech();
      if (tts.speakingId?.startsWith("guide-")) {
        tts.stop();
      }
    }
    setOpen(nextOpen);
  }

  async function ask(text: string) {
    const q = text.trim();
    if (!q || busy) return;
    if (speech.state.status !== "idle") speech.stop();
    const requestLang = language;
    const history: AssistTurn[] = turns.slice(-MAX_ASSIST_HISTORY).map(({ role, text: txt }) => ({ role, text: txt }));
    setTurns((prev) => [...prev, { id: nextId.current++, role: "user", text: q, lang: requestLang }]);
    setQuestion("");
    setFailed(null);
    setBusy(true);
    try {
      const res = await api.assist(
        { question: q, session_id: session?.session_id ?? null, history, language: requestLang },
        session,
      );
      const answerId = nextId.current++;
      setTurns((prev) => [
        ...prev,
        {
          id: answerId,
          role: "assistant",
          text: res.answer,
          lang: requestLang,
          suggestions: res.suggestions,
          // Contract: never an acceptance. Enforce it here too, so the Guide can't steer toward a binding message.
          draft: res.draft_message && !looksLikeAcceptance(res.draft_message) ? res.draft_message : null,
          mode: res.mode,
        },
      ]);
      if (
        openRef.current &&
        autoReadRef.current &&
        languageRef.current === requestLang &&
        !isMicActive() &&
        tts.supported
      ) {
        tts.speak(`guide-${answerId}`, res.answer, requestLang);
      }
    } catch (e) {
      // Drop the unanswered question from history; offer to ask again.
      setTurns((prev) => prev.slice(0, -1));
      setFailed({ question: q, detail: asApiError(e).detail });
    } finally {
      setBusy(false);
    }
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void ask(question);
    }
  }

  function applyDraft(draft: string) {
    prefillComposer(draft);
    handleOpenChange(false);
    toast(t.helper.toastAddedTitle, { description: t.helper.toastAddedDesc });
  }

  const lastAssistant = [...turns].reverse().find((turn) => turn.role === "assistant");
  const chips = busy ? [] : (lastAssistant?.suggestions ?? (turns.length === 0 ? [...t.helper.starters] : []));
  const over = question.length > MAX_ASSIST_QUESTION_CHARS;

  return (
    <Sheet open={open} onOpenChange={handleOpenChange}>
      <SheetContent
        side={wide ? "right" : "bottom"}
        className={cn("flex flex-col gap-0 p-0", wide ? "w-full sm:max-w-md" : "h-[85dvh] rounded-t-2xl")}
      >
        <SheetHeader className="border-b px-5 py-4 pr-12">
          <div className="flex items-center gap-3">
            <GuideAvatar />
            <div className="min-w-0 flex-1">
              <SheetTitle>{t.helper.title}</SheetTitle>
              <SheetDescription className="text-xs">{t.helper.description}</SheetDescription>
            </div>
          </div>
          {tts.supported && (
            <div className="pt-2">
              <Button
                type="button"
                size="sm"
                variant="outline"
                aria-pressed={autoRead}
                onClick={toggleAutoRead}
                className={cn(
                  "h-8 text-xs max-sm:h-10",
                  autoRead && "border-primary bg-accent text-accent-foreground",
                )}
              >
                {autoRead ? <Volume2 aria-hidden /> : <VolumeX aria-hidden />}
                {t.helper.autoReadLabel}
              </Button>
            </div>
          )}
        </SheetHeader>

        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4" aria-live="polite" aria-relevant="additions">
          {turns.length === 0 && !failed && (
            <div className="rounded-xl bg-muted/60 p-4 text-sm">
              <p className="font-medium">{t.helper.welcomeTitle}</p>
              <p className="mt-1 text-muted-foreground">{t.helper.welcomeBody}</p>
            </div>
          )}
          <ol className="flex flex-col gap-4">
            {turns.map((turn) => (
              <li key={turn.id} className={cn("flex flex-col gap-2", turn.role === "user" ? "items-end" : "items-start")}>
                {turn.role === "user" ? (
                  <p className="max-w-[85%] rounded-2xl rounded-br-md bg-you/12 px-3.5 py-2 text-sm whitespace-pre-wrap break-words">
                    <span className="sr-only">{t.helper.youAskedSr}</span>
                    {turn.text}
                  </p>
                ) : (
                  <GuideAnswer turn={turn} canPrefill={canPrefill} onUseDraft={applyDraft} />
                )}
              </li>
            ))}
            {busy && (
              <li className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
                <Loader2 className="size-4 animate-spin" aria-hidden /> {t.helper.thinking}
              </li>
            )}
          </ol>
          {failed && (
            <div role="alert" className="mt-4 rounded-xl border border-destructive/40 p-3 text-sm">
              <p className="font-medium text-destructive">{t.helper.failedTitle}</p>
              <p className="mt-0.5 text-muted-foreground">
                {formatTemplate(t.helper.failedBody, { detail: failed.detail })}
              </p>
              <Button size="sm" variant="outline" className="mt-2 max-sm:h-11" onClick={() => void ask(failed.question)}>
                <RotateCcw aria-hidden /> {t.helper.askAgain}
              </Button>
            </div>
          )}
          <div ref={endRef} />
        </div>

        <div className="border-t px-4 pt-3 pb-4">
          {chips.length > 0 && (
            <div className="mb-2.5 flex flex-wrap gap-2" role="group" aria-label={t.helper.suggestedAria}>
              {chips.map((c) => (
                <Button
                  key={c}
                  type="button"
                  variant="outline"
                  size="sm"
                  className="h-auto min-h-8 rounded-full py-1 text-left text-xs whitespace-normal max-sm:min-h-11"
                  onClick={() => void ask(c)}
                >
                  {c}
                </Button>
              ))}
            </div>
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void ask(question);
            }}
            className={cn(
              "flex items-end gap-1.5 rounded-xl border bg-card p-1.5 focus-within:border-ring",
              over && "border-destructive",
            )}
          >
            <label htmlFor="guide-input" className="sr-only">
              {t.helper.inputLabel}
            </label>
            <Textarea
              ref={inputRef}
              id="guide-input"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={onKeyDown}
              rows={1}
              maxLength={MAX_ASSIST_QUESTION_CHARS}
              placeholder={t.helper.placeholder}
              className="max-h-32 min-h-10 flex-1 resize-none border-0 bg-transparent px-2 py-2 shadow-none focus-visible:ring-0 focus-visible:outline-none dark:bg-transparent"
            />
            <MicButton speech={speech} disabled={busy} />
            <Button
              type="submit"
              size="icon"
              aria-label={t.helper.askAria}
              disabled={busy || !question.trim() || over}
              className="rounded-full max-sm:size-11"
            >
              <ArrowUp aria-hidden />
            </Button>
          </form>
          <VoiceStatus speech={speech} />
        </div>
      </SheetContent>
    </Sheet>
  );
}

function GuideAvatar() {
  return (
    <span className="grid size-10 shrink-0 place-items-center rounded-full bg-you text-background" aria-hidden>
      <LifeBuoy className="size-5" />
    </span>
  );
}

function GuideAnswer({
  turn,
  canPrefill,
  onUseDraft,
}: {
  turn: GuideTurn;
  canPrefill: boolean;
  onUseDraft: (draft: string) => void;
}) {
  const detailed = useViewMode().mode === "detailed";
  const { t, tts } = useLanguage();
  const speechId = `guide-${turn.id}`;
  const speaking = tts.speakingId === speechId;

  return (
    <div className="flex max-w-[92%] gap-2.5">
      <span className="mt-0.5 grid size-6 shrink-0 place-items-center rounded-full bg-you text-background" aria-hidden>
        <LifeBuoy className="size-3.5" />
      </span>
      <div className="min-w-0">
        <p className="text-sm whitespace-pre-wrap break-words">
          <span className="sr-only">{t.helper.guideSr}</span>
          {turn.text}
        </p>
        <div className="mt-1.5 flex flex-wrap items-center gap-2">
          {turn.draft && canPrefill && (
            <Button size="sm" variant="secondary" className="max-sm:h-11" onClick={() => onUseDraft(turn.draft!)}>
              <PenLine aria-hidden /> {t.helper.useInMessage}
            </Button>
          )}
          {tts.supported && (
            <Button
              size="sm"
              variant="ghost"
              className="h-7 px-2 text-xs text-muted-foreground max-sm:h-11"
              onClick={() => tts.toggle(speechId, turn.text, turn.lang)}
              aria-pressed={speaking}
            >
              {speaking ? <VolumeX aria-hidden /> : <Volume2 aria-hidden />}
              {speaking ? t.common.stopReading : t.common.readAloud}
            </Button>
          )}
          {detailed && turn.mode === "mock" && (
            // A rules-based answer (the model wasn't used). Not an error and not the app's live/mock mode.
            <Badge variant="outline" className="border-dashed text-[11px] font-normal text-muted-foreground">
              {t.helper.quickAnswer}
            </Badge>
          )}
        </div>
        {turn.draft && canPrefill && (
          <p className="mt-1.5 rounded-lg border border-dashed px-2.5 py-1.5 text-xs text-muted-foreground">
            {t.helper.draftPrefix}
            <span className="text-foreground">{turn.draft}</span>
          </p>
        )}
      </div>
    </div>
  );
}
