"use client";

import type { SessionView } from "@/lib/types";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

/**
 * Links the helper ("Guide") to the rest of the app without coupling it to the negotiation:
 * - the open session's public view (so the Guide can describe where it stands);
 * - a one-way "prefill the composer" bridge. The Guide can never send a negotiation message.
 */
interface HelperContextValue {
  open: boolean;
  setOpen: (open: boolean) => void;
  /** The public SessionView on screen, if a negotiation is open. */
  session: SessionView | null;
  setSession: (view: SessionView | null) => void;
  /** Present only while a negotiation composer is mounted and accepting input. */
  canPrefill: boolean;
  prefillComposer: (text: string) => void;
  registerComposer: (fn: ((text: string) => void) | null) => void;
}

const HelperContext = createContext<HelperContextValue | null>(null);

export function HelperProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [session, setSession] = useState<SessionView | null>(null);
  const [canPrefill, setCanPrefill] = useState(false);
  const composer = useRef<((text: string) => void) | null>(null);

  const registerComposer = useCallback((fn: ((text: string) => void) | null) => {
    composer.current = fn;
    setCanPrefill(fn !== null);
  }, []);
  const prefillComposer = useCallback((text: string) => composer.current?.(text), []);

  const value = useMemo(
    () => ({ open, setOpen, session, setSession, canPrefill, prefillComposer, registerComposer }),
    [open, session, canPrefill, prefillComposer, registerComposer],
  );
  return <HelperContext.Provider value={value}>{children}</HelperContext.Provider>;
}

export function useHelper(): HelperContextValue {
  const ctx = useContext(HelperContext);
  if (!ctx) throw new Error("useHelper must be used inside HelperProvider");
  return ctx;
}

/** Called by the negotiation workspace: tell the Guide which session is open and how to prefill. */
export function useHelperBridge(view: SessionView, prefill: ((text: string) => void) | null) {
  const { setSession, registerComposer } = useHelper();
  useEffect(() => {
    setSession(view);
  }, [view, setSession]);
  useEffect(() => () => setSession(null), [setSession]);
  useEffect(() => {
    registerComposer(prefill);
    return () => registerComposer(null);
  }, [prefill, registerComposer]);
}
