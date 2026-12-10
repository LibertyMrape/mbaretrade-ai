// Framework-free state machine around the Web Speech API's SpeechSynthesis (Text-to-Speech).
// Kept free of React and `@/` path aliases so it can be unit-tested with a fake synthesizer
// (see tests/tts-controller.test.mjs).

import type { Language } from "../lib/i18n/types";

export interface TtsVoiceLike {
  lang: string;
  name?: string;
  default?: boolean;
}

export interface TtsUtteranceLike {
  text: string;
  lang: string;
  voice: TtsVoiceLike | null;
  rate: number;
  onend: (() => void) | null;
  onerror: (() => void) | null;
}

export interface SpeechSynthesisLike {
  getVoices(): readonly TtsVoiceLike[];
  speak(utterance: TtsUtteranceLike): void;
  cancel(): void;
  addEventListener?: (type: "voiceschanged", listener: () => void) => void;
  removeEventListener?: (type: "voiceschanged", listener: () => void) => void;
}

export type UtteranceFactory = (text: string) => TtsUtteranceLike;

export interface TtsState {
  speakingId: string | null;
}

export const TTS_IDLE: TtsState = { speakingId: null };

export const TTS_VOICE_PRIORITIES: Record<Language, readonly string[]> = {
  en: ["en-ZA", "en"],
  sn: ["sn-ZW", "sn", "en-ZA", "en"],
  nd: ["nd-ZW", "nd", "zu-ZA", "en-ZA", "en"],
};

/**
 * Pick the best available SpeechSynthesisVoice matching a language's priority list.
 * Matches exact BCP-47 tags first, then base language prefixes (case-insensitive).
 */
export function pickVoice(voices: readonly TtsVoiceLike[], language: Language): TtsVoiceLike | null {
  if (voices.length === 0) return null;
  const priorities = TTS_VOICE_PRIORITIES[language] ?? TTS_VOICE_PRIORITIES.en;
  for (const target of priorities) {
    const t = target.toLowerCase().replace(/_/g, "-");
    const exact = voices.find((v) => v.lang.toLowerCase().replace(/_/g, "-") === t);
    if (exact) return exact;
    const prefix = voices.find((v) => v.lang.toLowerCase().replace(/_/g, "-").startsWith(`${t}-`));
    if (prefix) return prefix;
  }
  return null;
}

/**
 * Normalise currency symbols and trading shorthand so TTS voices pronounce prices cleanly
 * instead of reading "US dollar sign" or awkward punctuation.
 */
export function formatTextForSpeech(text: string, language: Language): string {
  const usdUnit = language === "sn" ? "madhora eUS" : language === "nd" ? "amadola eUS" : "US dollars";
  const timesWord = language === "sn" ? "zvakapetwa" : language === "nd" ? "phindwe" : "times";

  return text
    .replace(/([a-zA-Z]+-?)?(?:US\$|USD)\s*(\d[\d,]*(?:\.\d{1,2})?)/gi, (_, pre: string | undefined, amt: string) => {
      const cleanAmt = `${amt.replace(/,/g, "")} ${usdUnit}`;
      if (!pre) return cleanAmt;
      const prefix = pre.endsWith("-") ? pre.slice(0, -1) : pre;
      return `${prefix} ${cleanAmt}`;
    })
    .replace(/(^|[\s(])\$(\d[\d,]*(?:\.\d{1,2})?)/g, (_, pre: string, amt: string) => `${pre}${amt.replace(/,/g, "")} ${usdUnit}`)
    .replace(/([a-zA-Z]+-?)?ZiG\s*(\d[\d,]*(?:\.\d{1,2})?)/gi, (_, pre: string | undefined, amt: string) => {
      const cleanAmt = `${amt.replace(/,/g, "")} ZiG`;
      if (!pre) return cleanAmt;
      const prefix = pre.endsWith("-") ? pre.slice(0, -1) : pre;
      return `${prefix} ${cleanAmt}`;
    })
    .replace(/\s*×\s*/g, ` ${timesWord} `)
    .replace(/\s+/g, " ")
    .trim();
}

export interface TtsController {
  readonly supported: boolean;
  getState(): TtsState;
  subscribe(listener: () => void): () => void;
  speak(id: string, text: string, language: Language): void;
  /** Toggle speech for `id`: stops if already speaking `id`, otherwise starts speaking `text`. */
  toggle(id: string, text: string, language: Language): void;
  stop(): void;
}

const defaultUtteranceFactory: UtteranceFactory = (text) => {
  const u = new SpeechSynthesisUtterance(text);
  return u as unknown as TtsUtteranceLike;
};

export function createTtsController(
  synth: SpeechSynthesisLike | null,
  makeUtterance: UtteranceFactory = defaultUtteranceFactory,
): TtsController {
  let state: TtsState = TTS_IDLE;
  let activeToken = 0;
  const listeners = new Set<() => void>();

  const set = (next: TtsState) => {
    if (state.speakingId === next.speakingId) return;
    state = next;
    listeners.forEach((l) => l());
  };

  function stop() {
    activeToken += 1;
    if (synth) {
      try {
        synth.cancel();
      } catch {
        /* ignore */
      }
    }
    set({ speakingId: null });
  }

  function speak(id: string, text: string, language: Language) {
    if (!synth) return;
    const spoken = formatTextForSpeech(text, language);
    if (!spoken) return;

    activeToken += 1;
    const token = activeToken;
    try {
      synth.cancel();
    } catch {
      /* ignore */
    }

    const utterance = makeUtterance(spoken);
    const voices = synth.getVoices ? synth.getVoices() : [];
    const voice = pickVoice(voices, language);
    if (voice) {
      utterance.voice = voice;
      utterance.lang = voice.lang;
    } else {
      utterance.lang = "en-ZA";
    }
    utterance.rate = 0.96;

    const finish = () => {
      if (activeToken !== token) return;
      set({ speakingId: null });
    };
    utterance.onend = finish;
    utterance.onerror = finish;

    set({ speakingId: id });
    try {
      synth.speak(utterance);
    } catch {
      finish();
    }
  }

  function toggle(id: string, text: string, language: Language) {
    if (state.speakingId === id) {
      stop();
    } else {
      speak(id, text, language);
    }
  }

  return {
    supported: synth !== null,
    getState: () => state,
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    speak,
    toggle,
    stop,
  };
}
