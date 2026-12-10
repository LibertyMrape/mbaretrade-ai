"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useStoredState } from "@/hooks/use-stored-state";
import { useTts, type TtsHandle } from "@/hooks/use-tts";
import { getDictionary, LANGUAGE_META, LANGUAGES } from "@/lib/i18n/dictionaries";
import type { Dictionary, Language, LanguageMeta } from "@/lib/i18n/types";

const AUTO_READ_VALUES = ["on", "off"] as const;
type AutoReadStored = (typeof AUTO_READ_VALUES)[number];

export interface LanguageContextValue {
  language: Language;
  setLanguage: (lang: Language) => void;
  t: Dictionary;
  meta: LanguageMeta;
  autoRead: boolean;
  setAutoRead: (enabled: boolean) => void;
  toggleAutoRead: () => void;
  tts: TtsHandle;
  /** True while any microphone voice-input session is actively recording. */
  micActive: boolean;
  /** Synchronous check for active microphone recording (safe inside async callbacks). */
  isMicActive: () => boolean;
  /** Register an active microphone session; call the returned function when recording stops or unmounts. */
  acquireMic: () => () => void;
}

const LanguageContext = createContext<LanguageContextValue | null>(null);

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setLanguageRaw] = useStoredState<Language>("mbaretrade.language", "en", LANGUAGES);
  const [autoReadRaw, setAutoReadRaw] = useStoredState<AutoReadStored>("mbaretrade.voice_autoread", "off", AUTO_READ_VALUES);
  const tts = useTts();
  const { stop: stopTts } = tts;
  const autoRead = autoReadRaw === "on";
  const [micCount, setMicCount] = useState(0);
  const micCountRef = useRef(0);

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  const acquireMic = useCallback(() => {
    micCountRef.current += 1;
    setMicCount(micCountRef.current);
    let released = false;
    return () => {
      if (released) return;
      released = true;
      micCountRef.current = Math.max(0, micCountRef.current - 1);
      setMicCount(micCountRef.current);
    };
  }, []);

  const isMicActive = useCallback(() => micCountRef.current > 0, []);

  // Stop active speech cleanly when switching language so audio never continues in the old language.
  const setLanguage = useCallback(
    (next: Language) => {
      if (next !== language) stopTts();
      setLanguageRaw(next);
    },
    [language, setLanguageRaw, stopTts],
  );

  const setAutoRead = useCallback(
    (enabled: boolean) => {
      if (!enabled) stopTts();
      setAutoReadRaw(enabled ? "on" : "off");
    },
    [setAutoReadRaw, stopTts],
  );

  const toggleAutoRead = useCallback(() => {
    setAutoRead(!autoRead);
  }, [autoRead, setAutoRead]);

  const micActive = micCount > 0;

  const value = useMemo<LanguageContextValue>(
    () => ({
      language,
      setLanguage,
      t: getDictionary(language),
      meta: LANGUAGE_META[language],
      autoRead,
      setAutoRead,
      toggleAutoRead,
      tts,
      micActive,
      isMicActive,
      acquireMic,
    }),
    [language, setLanguage, autoRead, setAutoRead, toggleAutoRead, tts, micActive, isMicActive, acquireMic],
  );

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLanguage(): LanguageContextValue {
  const ctx = useContext(LanguageContext);
  if (!ctx) throw new Error("useLanguage must be used inside LanguageProvider");
  return ctx;
}
