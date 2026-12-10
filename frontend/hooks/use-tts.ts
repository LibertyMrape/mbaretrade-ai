"use client";

import { useCallback, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import type { Language } from "@/lib/i18n/types";
import { createTtsController, TTS_IDLE, type SpeechSynthesisLike, type TtsState } from "./tts-controller";

function browserSynth(): SpeechSynthesisLike | null {
  if (typeof window === "undefined" || !("speechSynthesis" in window) || typeof SpeechSynthesisUtterance === "undefined") {
    return null;
  }
  return window.speechSynthesis as unknown as SpeechSynthesisLike;
}

const noopSubscribe = () => () => {};

export interface TtsHandle {
  supported: boolean;
  speakingId: string | null;
  speak: (id: string, text: string, language: Language) => void;
  toggle: (id: string, text: string, language: Language) => void;
  stop: () => void;
}

/**
 * Hydration-safe Text-to-Speech hook built on `createTtsController`.
 * Pre-warms Chromium's async voice list and cancels cleanly on unmount.
 */
export function useTts(): TtsHandle {
  const [controller] = useState(() => createTtsController(browserSynth()));
  const hydrated = useSyncExternalStore(noopSubscribe, () => true, () => false);
  const state: TtsState = useSyncExternalStore(controller.subscribe, controller.getState, () => TTS_IDLE);

  useEffect(() => {
    const synth = browserSynth();
    if (!synth) return;
    const warm = () => {
      try {
        synth.getVoices();
      } catch {
        /* ignore */
      }
    };
    warm();
    synth.addEventListener?.("voiceschanged", warm);
    return () => {
      synth.removeEventListener?.("voiceschanged", warm);
    };
  }, []);

  useEffect(() => () => controller.stop(), [controller]);

  const speak = useCallback(
    (id: string, text: string, language: Language) => controller.speak(id, text, language),
    [controller],
  );
  const toggle = useCallback(
    (id: string, text: string, language: Language) => controller.toggle(id, text, language),
    [controller],
  );
  const stop = useCallback(() => controller.stop(), [controller]);
  const supported = hydrated && controller.supported;
  const speakingId = state.speakingId;

  return useMemo<TtsHandle>(
    () => ({
      supported,
      speakingId,
      speak,
      toggle,
      stop,
    }),
    [supported, speakingId, speak, toggle, stop],
  );
}
