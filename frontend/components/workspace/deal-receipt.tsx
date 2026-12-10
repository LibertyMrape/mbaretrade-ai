"use client";

import { Check, Copy, Download, ImageDown, Loader2 } from "lucide-react";
import { useTheme } from "next-themes";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { useLanguage } from "@/components/language-provider";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Separator } from "@/components/ui/separator";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import { currencySymbol, formatMoney, groupThousands } from "@/lib/money";
import { receiptRefCode, type ReceiptImageData } from "@/lib/receipt-image";
import type { SessionView, Terms } from "@/lib/types";
import { downloadTranscriptText, termsText } from "./exports";
import { localizedYourSideLabel } from "./labels";
import { downloadDealReceiptImage } from "./receipt-export";

function formatAgreedTime(view: SessionView): string {
  const lastAt = view.transcript.length > 0 ? view.transcript[view.transcript.length - 1].at : null;
  const date = lastAt ? new Date(lastAt) : new Date();
  const valid = Number.isFinite(date.getTime()) ? date : new Date();
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(valid);
}

export function DealReceipt({
  view,
  terms,
  open,
  onOpenChange,
}: {
  view: SessionView;
  terms: Terms;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useLanguage();
  const { resolvedTheme } = useTheme();
  const [copied, setCopied] = useState(false);
  const [savingImg, setSavingImg] = useState(false);

  const sideLabel = localizedYourSideLabel(view.agent_role, t);
  const refCode = receiptRefCode(view.session_id);
  const agreedAt = useMemo(() => formatAgreedTime(view), [view]);

  const marketRange = `${formatMoney(view.scenario.market_low, terms.currency)} – ${formatMoney(view.scenario.market_high, terms.currency)}`;

  function buildImageData(): ReceiptImageData {
    return {
      theme: resolvedTheme === "light" ? "light" : "dark",
      item: view.scenario.item,
      sideLabel,
      scenarioId: view.scenario.id,
      sessionId: view.session_id,
      currencySymbol: currencySymbol(terms.currency),
      unitPriceGrouped: groupThousands(terms.unit_price),
      unit: terms.unit,
      quantity: terms.quantity,
      totalFormatted: formatMoney(terms.total, terms.currency),
      currency: terms.currency,
      marketRangeFormatted: marketRange,
      agreedAtFormatted: agreedAt,
      labels: {
        appName: t.common.appName,
        subtitle: t.dealReceipt.subtitle,
        verifiedStamp: t.dealReceipt.verifiedStamp,
        unitPrice: t.dealReceipt.unitPrice,
        perUnitLine: formatTemplate(t.common.perUnitPrefix, { unit: terms.unit }),
        quantity: t.dealReceipt.quantity,
        total: t.dealReceipt.total,
        currency: t.dealReceipt.currency,
        marketGuide: t.dealReceipt.marketGuide,
        agreedAt: t.dealReceipt.agreedAt,
        reference: t.dealReceipt.reference,
        bindingFooter: t.dealReceipt.bindingFooter,
      },
    };
  }

  async function saveImage() {
    if (savingImg) return;
    setSavingImg(true);
    try {
      await downloadDealReceiptImage(buildImageData());
      toast.success(t.dealReceipt.toastImageSaved);
    } catch {
      toast.error(t.dealReceipt.toastImageFailed);
    } finally {
      setSavingImg(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(termsText(view, terms));
      setCopied(true);
      toast.success(t.dealReceipt.toastCopied);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      toast.error(t.dealReceipt.toastCopyFailedTitle, {
        description: t.dealReceipt.toastCopyFailedDesc,
      });
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t.dealReceipt.title}</DialogTitle>
          <DialogDescription>
            {formatTemplate(t.dealReceipt.description, {
              item: view.scenario.item,
              side: sideLabel.toLowerCase(),
            })}
          </DialogDescription>
        </DialogHeader>

        <div className="rounded-xl border border-deal/25 bg-deal-wash p-5">
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm text-muted-foreground">{t.dealReceipt.unitPrice}</p>
            <span className="rounded-full bg-deal px-2.5 py-0.5 text-[11px] font-bold tracking-wide text-deal-foreground uppercase">
              {t.dealReceipt.verifiedStamp}
            </span>
          </div>
          <p className="price mt-1 text-price">
            <span className="text-2xl font-medium">{currencySymbol(terms.currency)}</span>
            {groupThousands(terms.unit_price)}
          </p>
          <p className="mt-1 text-sm text-muted-foreground">
            {formatTemplate(t.common.perUnitPrefix, { unit: terms.unit })}
          </p>
          <Separator className="my-4" />
          <dl className="tnum grid grid-cols-2 gap-y-2 text-sm">
            <dt className="text-muted-foreground">{t.dealReceipt.quantity}</dt>
            <dd className="text-right font-medium">
              {terms.quantity} × {terms.unit}
            </dd>
            <dt className="text-muted-foreground">{t.dealReceipt.total}</dt>
            <dd className="text-right text-base font-semibold">{formatMoney(terms.total, terms.currency)}</dd>
            <dt className="text-muted-foreground">{t.dealReceipt.currency}</dt>
            <dd className="text-right font-medium">{terms.currency}</dd>
            <dt className="text-muted-foreground">{t.dealReceipt.reference}</dt>
            <dd className="text-right font-mono text-xs font-medium">{refCode}</dd>
            <dt className="text-muted-foreground">{t.dealReceipt.agreedAt}</dt>
            <dd className="text-right text-xs font-medium">{agreedAt}</dd>
          </dl>
        </div>

        <DialogFooter className="flex-col gap-2 sm:flex-col">
          <Button className="w-full gap-2" disabled={savingImg} onClick={() => void saveImage()}>
            {savingImg ? <Loader2 className="animate-spin" aria-hidden /> : <ImageDown aria-hidden />}
            {savingImg ? t.dealReceipt.savingImage : t.dealReceipt.downloadImage}
          </Button>
          <div className="grid w-full grid-cols-2 gap-2">
            <Button variant="outline" onClick={() => downloadTranscriptText(view)}>
              <Download aria-hidden /> {t.dealReceipt.downloadTranscript}
            </Button>
            <Button variant="outline" onClick={() => void copy()}>
              {copied ? <Check aria-hidden /> : <Copy aria-hidden />}{" "}
              {copied ? t.dealReceipt.copied : t.dealReceipt.copyTerms}
            </Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
