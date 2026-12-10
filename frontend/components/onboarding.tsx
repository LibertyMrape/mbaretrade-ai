"use client";

import { useState } from "react";
import { ChartNoAxesColumn, LifeBuoy, ShieldCheck, Volume2, VolumeX } from "lucide-react";
import { useStoredState } from "@/hooks/use-stored-state";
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
import { cn } from "@/lib/utils";
import { useLanguage } from "./language-provider";
import { LanguageSwitcher } from "./language-switcher";

const STEP_ICONS = [ChartNoAxesColumn, ShieldCheck, LifeBuoy] as const;

/** A short first-run intro, shown once and remembered in this browser. */
export function Onboarding() {
  const [seen, setSeen] = useStoredState<"yes" | "no">("mbaretrade.onboarded", "no", ["yes", "no"]);
  const [step, setStep] = useState(0);
  const { language, t, tts } = useLanguage();
  const open = seen === "no";
  const Icon = STEP_ICONS[step];
  const { title, body } = t.onboarding.steps[step];
  const last = step === t.onboarding.steps.length - 1;
  const speechId = `onboarding-step-${step}`;
  const isSpeaking = tts.speakingId === speechId;

  function closeOnboarding() {
    tts.stop();
    setSeen("yes");
  }

  function advance() {
    tts.stop();
    if (last) setSeen("yes");
    else setStep(step + 1);
  }

  return (
    <Dialog open={open} onOpenChange={(o) => !o && closeOnboarding()}>
      <DialogContent className="sm:max-w-sm">
        <div className="grid gap-1.5 pt-1">
          <p className="text-xs font-medium text-muted-foreground">{t.onboarding.languagePrompt}</p>
          <LanguageSwitcher variant="full" />
        </div>
        <DialogHeader className="items-start text-left">
          <div className="mb-2 flex w-full items-center justify-between gap-2">
            <span className="grid size-10 place-items-center rounded-full bg-accent text-accent-foreground" aria-hidden>
              <Icon className="size-5" />
            </span>
            {tts.supported && (
              <Button
                type="button"
                size="sm"
                variant="outline"
                aria-pressed={isSpeaking}
                onClick={() => tts.toggle(speechId, `${title}. ${body}`, language)}
                className="h-8 text-xs max-sm:h-11"
              >
                {isSpeaking ? <VolumeX aria-hidden /> : <Volume2 aria-hidden />}
                {isSpeaking ? t.common.stopReading : t.common.readAloud}
              </Button>
            )}
          </div>
          <p className="tnum text-xs text-muted-foreground">
            {formatTemplate(t.onboarding.stepOf, { current: step + 1, total: t.onboarding.steps.length })}
          </p>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{body}</DialogDescription>
        </DialogHeader>
        <div className="flex gap-1.5" aria-hidden>
          {t.onboarding.steps.map((_, i) => (
            <span key={i} className={cn("h-1 flex-1 rounded-full", i <= step ? "bg-primary" : "bg-muted")} />
          ))}
        </div>
        <DialogFooter className="gap-2 sm:justify-between">
          <Button variant="ghost" onClick={closeOnboarding} className="max-sm:h-11">
            {t.onboarding.skipIntro}
          </Button>
          <Button onClick={advance} className="max-sm:h-11">
            {last ? t.onboarding.gotIt : t.onboarding.next}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
