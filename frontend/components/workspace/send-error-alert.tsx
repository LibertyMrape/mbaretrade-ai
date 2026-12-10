"use client";

import { RefreshCw } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useLanguage } from "@/components/language-provider";
import type { SendError } from "./use-negotiation";

/** What happened and what to do next, for each kind of send failure. */
export function SendErrorAlert({ error, canRetry, onRetry }: { error: SendError; canRetry: boolean; onRetry: () => void }) {
  const { t } = useLanguage();
  const title = error.closed
    ? t.sendError.closedTitle
    : error.retryable
      ? t.sendError.retryableTitle
      : t.sendError.rejectedTitle;
  const next = error.closed
    ? t.sendError.closedNext
    : error.retryable
      ? t.sendError.retryableNext
      : t.sendError.rejectedNext;
  return (
    <Alert variant={error.retryable || error.closed ? "destructive" : "default"}>
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>
        <p>
          {error.detail} {next}
        </p>
        {error.retryable && canRetry && (
          <Button size="sm" variant="outline" onClick={onRetry} className="mt-1 max-sm:h-11">
            <RefreshCw aria-hidden /> {t.sendError.sendAgain}
          </Button>
        )}
      </AlertDescription>
    </Alert>
  );
}
