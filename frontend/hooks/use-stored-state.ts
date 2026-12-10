"use client";

import { useCallback, useSyncExternalStore } from "react";

// UI preferences only (view mode, onboarding seen). Never negotiation data: the session_id
// in lib/session-store.ts is the only session state kept in the browser.

const listeners = new Set<() => void>();

function read(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  const onStorage = () => listener();
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

/** A string preference in localStorage, limited to `allowed` values. Server render uses `fallback`. */
export function useStoredState<T extends string>(key: string, fallback: T, allowed: readonly T[]) {
  const raw = useSyncExternalStore(
    subscribe,
    () => read(key),
    () => null,
  );
  const value = raw !== null && (allowed as readonly string[]).includes(raw) ? (raw as T) : fallback;
  const setValue = useCallback(
    (next: T) => {
      try {
        window.localStorage.setItem(key, next);
      } catch {
        /* storage unavailable: the choice lasts until reload */
      }
      listeners.forEach((l) => l());
    },
    [key],
  );
  return [value, setValue] as const;
}
