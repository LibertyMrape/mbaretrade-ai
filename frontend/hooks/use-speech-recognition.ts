"use client";

import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import {
  createSpeechController,
  DEFAULT_LANGS,
  IDLE,
  type RecognizerFactory,
  type SpeechState,
} from "./speech-controller";

type SpeechWindow = Window & {
  SpeechRecognition?: new () => unknown;
  webkitSpeechRecognition?: new () => unknown;
};

function browserFactory(): RecognizerFactory | null {
  if (typeof window === "undefined") return null;
  const w = window as SpeechWindow;
  const Ctor = w.SpeechRecognition ?? w.webkitSpeechRecognition;
  if (!Ctor) return null;
  return () => new Ctor() as ReturnType<RecognizerFactory>;
}

const noopSubscribe = () => () => {};

/**
 * Voice to text. `onFinal` receives the transcript when a recording ends; the caller puts it
 * in an input for the user to review. This hook never sends anything.
 */
export function useSpeechRecognition(onFinal: (text: string) => void, langs: readonly string[] = DEFAULT_LANGS) {
  const langsKey = langs.join(",");
  const [controller] = useState(() => createSpeechController(browserFactory(), undefined, langs));
  useEffect(() => controller.setOnFinal(onFinal), [controller, onFinal]);
  useEffect(() => {
    controller.setLanguages(langsKey ? langsKey.split(",") : DEFAULT_LANGS);
  }, [controller, langsKey]);
  // Only report support after hydration, so server and client render the same markup.
  const hydrated = useSyncExternalStore(noopSubscribe, () => true, () => false);
  const state: SpeechState = useSyncExternalStore(controller.subscribe, controller.getState, () => IDLE);

  useEffect(() => () => controller.cancel(), [controller]);

  const supported = hydrated && controller.supported;
  return useMemo(
    () => ({
      supported,
      state,
      start: controller.start,
      stop: controller.stop,
      cancel: controller.cancel,
    }),
    [controller, state, supported],
  );
}
