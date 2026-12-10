"use client";

import Link from "next/link";
import { Mic, Square } from "lucide-react";
import { useEffect, useState } from "react";
import type { useSpeechRecognition } from "@/hooks/use-speech-recognition";
import { useStoredState } from "@/hooks/use-stored-state";
import type { SpeechError } from "@/hooks/speech-controller";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { useLanguage } from "./language-provider";

type Speech = ReturnType<typeof useSpeechRecognition>;

/** Local, per-browser record that the person read the voice notice and chose to use it. */
const CONSENT_KEY = "mbaretrade.voice_consent";

function voiceErrorText(code: SpeechError, v: ReturnType<typeof useLanguage>["t"]["voice"]): string {
  switch (code) {
    case "denied":
      return v.errorDenied;
    case "no-speech":
      return v.errorNoSpeech;
    case "network":
      return v.errorNetwork;
    case "unavailable":
      return v.errorUnavailable;
    default:
      return v.errorOther;
  }
}

/**
 * Mic toggle. Hidden entirely when the browser has no speech recognition. The first press
 * shows a one-time notice about the browser's speech service; nothing starts until the
 * person agrees.
 */
export function MicButton({ speech, disabled, className }: { speech: Speech; disabled?: boolean; className?: string }) {
  const { t, tts, acquireMic } = useLanguage();
  const [consent, setConsent] = useStoredState<"unset" | "granted">(CONSENT_KEY, "unset", ["unset", "granted"]);
  const [asking, setAsking] = useState(false);
  const listening = speech.supported && speech.state.status !== "idle";

  useEffect(() => {
    if (!listening) return;
    return acquireMic();
  }, [acquireMic, listening]);

  if (!speech.supported) return null;

  const onPress = () => {
    if (listening) return speech.stop();
    if (consent !== "granted") return setAsking(true);
    tts.stop();
    speech.start();
  };
  return (
    <>
      <Dialog open={asking} onOpenChange={setAsking}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{t.voice.consentTitle}</DialogTitle>
            <DialogDescription>{t.voice.consentDescription}</DialogDescription>
          </DialogHeader>
          <ul className="grid gap-1.5 text-sm text-muted-foreground">
            <li>{t.voice.consentBullet1}</li>
            <li>{t.voice.consentBullet2}</li>
            <li>
              {t.voice.consentBullet3Before}
              <Link href="/privacy" target="_blank" className="font-medium text-foreground underline underline-offset-4">
                {t.voice.privacyLink}
              </Link>
              .
            </li>
          </ul>
          <DialogFooter>
            <Button variant="outline" onClick={() => setAsking(false)} className="max-sm:h-11">
              {t.voice.notNow}
            </Button>
            <Button
              onClick={() => {
                setConsent("granted");
                setAsking(false);
                tts.stop();
                speech.start();
              }}
              className="max-sm:h-11"
            >
              {t.voice.useVoiceInput}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Tooltip>
        <TooltipTrigger asChild>
          <Button
            type="button"
            size="icon"
            variant={listening ? "destructive" : "ghost"}
            aria-pressed={listening}
            aria-label={listening ? t.voice.stopVoiceAria : t.voice.speakMessageAria}
            disabled={disabled && !listening}
            onClick={onPress}
            className={cn("rounded-full max-sm:size-11", className)}
          >
            {listening ? <Square className="fill-current" aria-hidden /> : <Mic aria-hidden />}
          </Button>
        </TooltipTrigger>
        <TooltipContent className="max-w-60">
          {listening ? t.voice.stopAndReviewTooltip : t.voice.privacyTooltip}
        </TooltipContent>
      </Tooltip>
    </>
  );
}

/** Live recording state and interim words, plus friendly errors and language fallback hint. Announced politely. */
export function VoiceStatus({ speech }: { speech: Speech }) {
  const { t, meta } = useLanguage();
  if (!speech.supported) return null;
  const { status, interim, final, error, fellBack, lang } = speech.state;
  return (
    <div aria-live="polite" className="empty:hidden">
      {status !== "idle" && (
        <div className="grid gap-1 px-1 pt-1.5 text-sm">
          <p className="flex items-start gap-2">
            <span className="relative mt-1.5 flex size-2.5 shrink-0" aria-hidden>
              <span className="absolute inline-flex size-full animate-ping rounded-full bg-destructive opacity-60" />
              <span className="relative inline-flex size-2.5 rounded-full bg-destructive" />
            </span>
            <span>
              <span className="font-medium">
                {status === "stopping" ? t.voice.finishing : t.voice.listening}
              </span>{" "}
              <span className="text-muted-foreground">
                {`${final} ${interim}`.trim() || t.voice.speakNowPrompt}
              </span>
            </span>
          </p>
          {fellBack && (
            <p className="pl-4.5 text-xs text-muted-foreground">
              {formatTemplate(t.voice.fallbackHint, { requested: meta.label, active: lang })}
            </p>
          )}
        </div>
      )}
      {status === "idle" && error && (
        <p className="px-1 pt-1.5 text-sm text-destructive">{voiceErrorText(error, t.voice)}</p>
      )}
    </div>
  );
}
