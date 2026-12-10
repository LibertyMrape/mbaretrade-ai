"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { api, getTransport, type Transport } from "@/lib/api";
import { asApiError } from "@/lib/errors";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import { clearSessionId, loadSessionId, saveSessionId } from "@/lib/session-store";
import type { EngineMode, SessionView } from "@/lib/types";
import { SiteFooter } from "./auth/site-footer";
import { HelperProvider } from "./helper/helper-context";
import { HelperSheet } from "./helper/helper-sheet";
import { useLanguage } from "./language-provider";
import { Onboarding } from "./onboarding";
import { SessionSetup, SetupSkeleton } from "./session-setup";
import { SiteHeader } from "./site-header";
import { StatusBar } from "./status-bar";
import { ViewModeProvider } from "./view-mode";
import { ModeIndicator } from "./workspace/labels";
import { Workspace } from "./workspace/workspace";

type Screen = { name: "booting" } | { name: "setup"; notice: string | null } | { name: "workspace"; view: SessionView };

export function AppShell() {
  const { t } = useLanguage();
  const tRef = useRef(t);
  useEffect(() => {
    tRef.current = t;
  }, [t]);

  const [screen, setScreen] = useState<Screen>({ name: "booting" });
  const [transport, setTransport] = useState<Transport | null>(null);
  /** Server engine mode from /api/health, shown on the setup screen before a session exists. */
  const [engineMode, setEngineMode] = useState<EngineMode | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const tr = await getTransport();
      if (cancelled) return;
      setTransport(tr);
      api
        .health()
        .then((h) => {
          if (!cancelled) setEngineMode(h.mode);
        })
        .catch(() => {
          /* indicator falls back to "Server connected" */
        });
      const stored = loadSessionId();
      if (!stored) {
        setScreen({ name: "setup", notice: null });
        return;
      }
      try {
        const view = await api.getSession(stored);
        if (!cancelled) setScreen({ name: "workspace", view });
      } catch (e) {
        const err = asApiError(e);
        if (err.isNotFound) clearSessionId();
        if (!cancelled) {
          const copy = tRef.current.appShell;
          setScreen({
            name: "setup",
            notice: err.isNotFound
              ? copy.lastSessionGone
              : formatTemplate(copy.lastSessionReopenFailed, { detail: err.detail }),
          });
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const onCreated = useCallback((view: SessionView) => {
    saveSessionId(view.session_id);
    setScreen({ name: "workspace", view });
  }, []);

  const onNewSession = useCallback(() => {
    clearSessionId();
    setScreen({ name: "setup", notice: null });
  }, []);

  const onSessionLost = useCallback((reason: string) => {
    const copy = tRef.current.appShell;
    clearSessionId();
    toast.error(copy.negotiationLostTitle, {
      description: formatTemplate(copy.negotiationLostToast, { reason }),
    });
    setScreen({ name: "setup", notice: formatTemplate(copy.negotiationLostNotice, { reason }) });
  }, []);

  return (
    <ViewModeProvider>
      <HelperProvider>
        {screen.name === "workspace" ? (
          <Workspace
            key={screen.view.session_id}
            initialView={screen.view}
            transport={transport}
            onNewSession={onNewSession}
            onSessionLost={onSessionLost}
          />
        ) : (
          <div className="flex min-h-dvh flex-col">
            <SiteHeader status={<ModeIndicator transport={transport} mode={engineMode} />} />
            <StatusBar stage="setup" />
            <main className="flex flex-1 flex-col">
              {screen.name === "booting" ? (
                <div role="status" aria-label={t.appShell.openingMarket}>
                  <SetupSkeleton />
                </div>
              ) : (
                <>
                  <SessionSetup onCreated={onCreated} notice={screen.notice} />
                  <Onboarding />
                  <SiteFooter className="mt-auto" />
                </>
              )}
            </main>
          </div>
        )}
        <HelperSheet />
      </HelperProvider>
    </ViewModeProvider>
  );
}
