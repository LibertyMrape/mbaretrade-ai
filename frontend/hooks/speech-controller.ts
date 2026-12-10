// Framework-free state machine around the Web Speech API's SpeechRecognition.
// Kept free of React and path aliases so it can be unit-tested with a fake recognizer
// (see tests/speech-controller.test.mjs).
//
// Voice only ever produces text for the user to review. Nothing here sends anything.

export type SpeechError = "denied" | "no-speech" | "network" | "unavailable" | "other";

export interface SpeechState {
  status: "idle" | "listening" | "stopping";
  /** Words still being recognised (not final yet). */
  interim: string;
  /** Final words recognised so far in this recording. */
  final: string;
  error: SpeechError | null;
  /** The language actually in use (e.g. "sn-ZW", or "en-ZA" after a fallback). */
  lang: string;
  /** True when the browser did not support the primary language and stepped down the fallback chain. */
  fellBack: boolean;
}

/** The subset of SpeechRecognition this controller uses. */
export interface RecognizerLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((e: RecognitionResultEventLike) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}

export interface RecognitionResultEventLike {
  resultIndex: number;
  results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }>;
}

export type RecognizerFactory = () => RecognizerLike;

export const PRIMARY_LANG = "en-ZA";
export const FALLBACK_LANG = "en-US";
export const DEFAULT_LANGS: readonly string[] = [PRIMARY_LANG, FALLBACK_LANG];

export const IDLE: SpeechState = {
  status: "idle",
  interim: "",
  final: "",
  error: null,
  lang: PRIMARY_LANG,
  fellBack: false,
};

function normaliseLangs(langs?: readonly string[]): string[] {
  const out: string[] = [];
  for (const raw of langs ?? []) {
    const trimmed = raw.trim();
    if (trimmed && !out.includes(trimmed)) out.push(trimmed);
  }
  return out.length > 0 ? out : [...DEFAULT_LANGS];
}

function mapError(code: string): SpeechError | null {
  switch (code) {
    case "not-allowed":
    case "service-not-allowed":
      return "denied";
    case "no-speech":
      return "no-speech";
    case "network":
      return "network";
    case "audio-capture":
      return "unavailable";
    case "aborted":
      return null; // we asked it to stop
    default:
      return "other";
  }
}

export interface SpeechController {
  readonly supported: boolean;
  getState(): SpeechState;
  subscribe(listener: () => void): () => void;
  start(): void;
  stop(): void;
  /** Stop without delivering text (e.g. the component unmounted). */
  cancel(): void;
  /** Replace the callback that receives final text. */
  setOnFinal(fn: (text: string) => void): void;
  /** Update the ordered speech recognition language fallback chain. */
  setLanguages(langs: readonly string[]): void;
}

/**
 * @param factory  creates a recognizer, or null when the browser has no speech support.
 * @param onFinal  called once per recording with the final transcript (trimmed, non-empty).
 * @param langs    ordered BCP-47 fallback chain (defaults to ["en-ZA", "en-US"]).
 */
export function createSpeechController(
  factory: RecognizerFactory | null,
  onFinal: (text: string) => void = () => {},
  langs: readonly string[] = DEFAULT_LANGS,
): SpeechController {
  let langChain = normaliseLangs(langs);
  let langIndex = 0;
  let state: SpeechState = { ...IDLE, lang: langChain[0] };
  let rec: RecognizerLike | null = null;
  let cancelled = false;
  const listeners = new Set<() => void>();

  const set = (patch: Partial<SpeechState>) => {
    state = { ...state, ...patch };
    listeners.forEach((l) => l());
  };

  function begin(lang: string, fellBack: boolean) {
    if (!factory) return;
    const r = factory();
    rec = r;
    r.lang = lang;
    r.continuous = true;
    r.interimResults = true;
    r.maxAlternatives = 1;
    r.onresult = (e) => {
      if (rec !== r) return;
      let interim = "";
      let finalText = state.final;
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        const t = res[0]?.transcript ?? "";
        if (res.isFinal) finalText = `${finalText} ${t}`.trim();
        else interim += t;
      }
      set({ final: finalText, interim: interim.trim() });
    };
    r.onerror = (e) => {
      if (rec !== r) return;
      if (e.error === "language-not-supported" && langIndex + 1 < langChain.length) {
        // Step cleanly to the next language in the chain. Detach this recognizer first so its onend is ignored.
        langIndex += 1;
        const nextLang = langChain[langIndex];
        rec = null;
        try {
          r.abort();
        } catch {
          /* ignore */
        }
        set({ lang: nextLang, fellBack: true });
        begin(nextLang, true);
        return;
      }
      const mapped = mapError(e.error);
      if (mapped) set({ error: mapped });
    };
    r.onend = () => {
      if (rec !== r) return;
      rec = null;
      const text = `${state.final} ${state.interim}`.trim();
      set({ status: "idle", interim: "", final: "" });
      if (!cancelled && text) onFinal(text);
    };
    try {
      r.start();
      set({ status: "listening", error: null, lang, fellBack });
    } catch {
      rec = null;
      set({ status: "idle", error: "unavailable" });
    }
  }

  return {
    supported: factory !== null,
    getState: () => state,
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    start() {
      if (!factory || state.status !== "idle") return;
      cancelled = false;
      langIndex = 0;
      const primary = langChain[0];
      set({ interim: "", final: "", error: null, lang: primary, fellBack: false });
      begin(primary, false);
    },
    stop() {
      if (!rec || state.status !== "listening") return;
      set({ status: "stopping" });
      rec.stop();
    },
    setOnFinal(fn) {
      onFinal = fn;
    },
    setLanguages(nextLangs) {
      const normalised = normaliseLangs(nextLangs);
      const changed =
        normalised.length !== langChain.length ||
        normalised.some((l, i) => l !== langChain[i]);
      if (!changed) return;
      langChain = normalised;
      langIndex = 0;
      if (state.status !== "idle") {
        cancelled = true;
        const r = rec;
        rec = null;
        if (r) {
          try {
            r.abort();
          } catch {
            /* ignore */
          }
        }
        set({ status: "idle", interim: "", final: "", lang: langChain[0], fellBack: false });
      } else if (state.lang !== langChain[0] || state.fellBack) {
        set({ lang: langChain[0], fellBack: false });
      }
    },
    cancel() {
      cancelled = true;
      const r = rec;
      rec = null;
      if (r) {
        try {
          r.abort();
        } catch {
          /* ignore */
        }
      }
      set({ status: "idle", interim: "", final: "", fellBack: false });
    },
  };
}
