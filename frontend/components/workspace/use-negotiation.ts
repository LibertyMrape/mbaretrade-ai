"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { asApiError, type ApiError } from "@/lib/errors";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import { formatMoney } from "@/lib/money";
import { isAgreed, type SessionView } from "@/lib/types";
import { newMessageId } from "@/lib/utils";
import { useLanguage } from "@/components/language-provider";
import type { PendingMessage } from "./timeline";

export interface SendError {
  detail: string;
  retryable: boolean;
  closed?: boolean;
}

/**
 * Negotiation state and the send path. Contract behaviour (unchanged):
 * - one message_id per send, reused on retry (idempotent);
 * - 409 session_closed refreshes and locks the composer;
 * - 404 means the session is lost;
 * - 413 / 422 keep the draft;
 * - retryable failures (503, network, timeout) keep a failed bubble that can be sent again.
 */
export function useNegotiation(initialView: SessionView, onSessionLost: (reason: string) => void) {
  const { language, t } = useLanguage();
  const [view, setView] = useState<SessionView>(initialView);
  const [pending, setPending] = useState<PendingMessage | null>(null);
  const [error, setError] = useState<SendError | null>(null);
  const [draft, setDraft] = useState("");
  /** Set when the server answers 409 but the refresh fails; locks the composer without inventing a status. */
  const [serverClosed, setServerClosed] = useState(false);
  const [receiptOpen, setReceiptOpen] = useState(false);
  /** Client-measured round trip per sent message_id, in ms (Detailed view). */
  const [latency, setLatency] = useState<Record<string, number>>({});
  const inFlight = useRef(false);
  const deliverRef = useRef<(msg: PendingMessage) => Promise<boolean>>(async () => false);

  /** Apply a fresh server view and announce outcome changes once. */
  const applyView = useCallback(
    (prev: SessionView, next: SessionView) => {
      setView(next);
      if (!isAgreed(prev) && isAgreed(next)) {
        const a = next.agreement;
        toast.success(t.workspace.toastAgreedTitle, {
          description: formatTemplate(t.workspace.toastAgreedDesc, {
            unitPrice: formatMoney(a.unit_price, a.currency),
            unit: a.unit,
            total: formatMoney(a.total, a.currency),
          }),
        });
        setReceiptOpen(true);
      } else if (prev.status !== "ended_no_deal" && next.status === "ended_no_deal") {
        toast(t.workspace.toastNoDealTitle, { description: t.workspace.toastNoDealDesc });
      }
    },
    [t],
  );

  const handleError = useCallback(
    async (err: ApiError, msg: PendingMessage) => {
      if (err.isNotFound) {
        onSessionLost(err.detail || t.workspace.sessionGoneFallback);
        return;
      }
      if (err.isSessionClosed) {
        setPending(null);
        setError({ detail: err.detail || t.workspace.sessionClosedFallback, retryable: false, closed: true });
        setServerClosed(true);
        try {
          applyView(view, await api.getSession(view.session_id));
        } catch {
          /* keep the last known view; the composer stays locked */
        }
        return;
      }
      if (err.retryable) {
        const failed: PendingMessage = { ...msg, state: "failed" };
        setPending(failed);
        setError({ detail: err.detail, retryable: true });
        toast.error(t.workspace.toastNotSentTitle, {
          description: t.workspace.toastNotSentDesc,
          action: { label: t.workspace.toastSendAgain, onClick: () => void deliverRef.current(failed) },
        });
        return;
      }
      // 413 / 422 / other: not retryable as-is. Drop the pending bubble; the draft stays.
      setPending(null);
      setError({ detail: err.detail, retryable: false });
    },
    [applyView, onSessionLost, t, view],
  );

  const deliver = useCallback(
    async (msg: PendingMessage): Promise<boolean> => {
      if (inFlight.current) return false;
      inFlight.current = true;
      setPending({ ...msg, state: "sending" });
      setError(null);
      const started = performance.now();
      try {
        const next = await api.sendMessage(view.session_id, { message_id: msg.id, text: msg.text, language });
        setLatency((l) => ({ ...l, [msg.id]: Math.round(performance.now() - started) }));
        applyView(view, next);
        setPending(null);
        setDraft((d) => (d === msg.text ? "" : d));
        return true;
      } catch (e) {
        await handleError(asApiError(e), msg);
        return false;
      } finally {
        inFlight.current = false;
      }
    },
    [applyView, handleError, language, view],
  );

  useEffect(() => {
    deliverRef.current = deliver;
  }, [deliver]);

  /** Send text; reuses the message_id when re-sending the exact text of a failed send. */
  const send = useCallback(
    (text: string) => {
      const id = pending?.state === "failed" && pending.text === text ? pending.id : newMessageId();
      return deliver({ id, text, state: "sending" });
    },
    [deliver, pending],
  );

  const retry = useCallback(() => {
    if (pending?.state === "failed") void deliver(pending);
  }, [deliver, pending]);

  return {
    view,
    pending,
    error,
    draft,
    setDraft,
    closed: view.status !== "active" || serverClosed,
    sending: pending?.state === "sending",
    latency,
    receiptOpen,
    setReceiptOpen,
    send,
    retry,
  };
}
