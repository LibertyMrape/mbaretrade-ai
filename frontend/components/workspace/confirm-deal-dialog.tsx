"use client";

import { ShieldCheck } from "lucide-react";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import { formatMoney, formatQuantity } from "@/lib/money";
import type { Terms } from "@/lib/types";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useLanguage } from "@/components/language-provider";

/**
 * Shown before sending a message that reads as accepting the agent's offer.
 * UX only: the backend stays the authority on whether a deal forms.
 */
export function ConfirmDealDialog({
  terms,
  message,
  open,
  onConfirm,
  onCancel,
}: {
  terms: Terms;
  message: string;
  open: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const { t } = useLanguage();
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onCancel()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t.confirmDeal.title}</DialogTitle>
          <DialogDescription>{t.confirmDeal.description}</DialogDescription>
        </DialogHeader>

        <dl className="tnum grid grid-cols-[auto_1fr] gap-x-6 gap-y-2.5 rounded-xl border p-4 text-sm">
          <dt className="text-muted-foreground">{t.confirmDeal.unitPrice}</dt>
          <dd className="text-right font-medium">
            {formatMoney(terms.unit_price, terms.currency)}{" "}
            {formatTemplate(t.common.perUnitPrefix, { unit: terms.unit })}
          </dd>
          <dt className="text-muted-foreground">{t.confirmDeal.quantity}</dt>
          <dd className="text-right font-medium">{formatQuantity(terms.quantity, terms.unit)}</dd>
          <dt className="text-muted-foreground">{t.confirmDeal.currency}</dt>
          <dd className="text-right font-medium">{terms.currency}</dd>
          <dt className="border-t pt-2.5 font-medium">{t.confirmDeal.total}</dt>
          <dd className="border-t pt-2.5 text-right text-lg font-semibold">{formatMoney(terms.total, terms.currency)}</dd>
        </dl>

        <p className="flex items-start gap-2 rounded-lg bg-destructive/8 px-3 py-2.5 text-sm">
          <ShieldCheck className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden />
          <span>
            <span className="font-medium">{t.confirmDeal.warningStrong}</span>{" "}
            <span className="text-muted-foreground">
              {formatTemplate(t.confirmDeal.warningMessage, { message: message.trim() })}
            </span>
          </span>
        </p>

        <DialogFooter className="gap-2">
          <Button variant="outline" onClick={onCancel} className="max-sm:h-11" autoFocus>
            {t.confirmDeal.keepNegotiating}
          </Button>
          <Button onClick={onConfirm} className="max-sm:h-11">
            {t.confirmDeal.confirmButton}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
