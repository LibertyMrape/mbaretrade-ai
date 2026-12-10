"use client";

import type { ReactNode } from "react";
import { ChevronUp } from "lucide-react";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import { formatMoney } from "@/lib/money";
import type { Terms } from "@/lib/types";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { useLanguage } from "@/components/language-provider";

/** Phones and tablets: the terms live in a bottom sheet behind a one-line summary. */
export function MobileTermsSheet({
  agreed,
  agentOffer,
  children,
}: {
  agreed: Terms | null;
  agentOffer: Terms | null;
  children: ReactNode;
}) {
  const { t } = useLanguage();
  const summary = agreed
    ? formatTemplate(t.workspace.termsSummaryAgreed, {
        unitPrice: formatMoney(agreed.unit_price, agreed.currency),
        total: formatMoney(agreed.total, agreed.currency),
      })
    : agentOffer
      ? formatTemplate(t.workspace.termsSummaryAgent, {
          unitPrice: formatMoney(agentOffer.unit_price, agentOffer.currency),
          total: formatMoney(agentOffer.total, agentOffer.currency),
        })
      : t.workspace.termsSummaryNone;
  return (
    <Sheet>
      <SheetTrigger asChild>
        <button
          type="button"
          className="flex min-h-11 w-full items-center gap-3 border-b bg-background px-4 py-2 text-left text-sm lg:hidden"
        >
          <span className="font-medium whitespace-nowrap">{t.workspace.termsMobileLabel}</span>
          <span className="tnum truncate text-muted-foreground">{summary}</span>
          <ChevronUp className="ml-auto size-4 shrink-0 text-muted-foreground" aria-hidden />
        </button>
      </SheetTrigger>
      <SheetContent side="bottom" className="max-h-[85dvh] overflow-y-auto rounded-t-2xl p-0">
        <SheetHeader className="px-5 pt-5 pb-0 sm:px-6">
          <SheetTitle>{t.workspace.termsHeading}</SheetTitle>
          <SheetDescription>{t.workspace.termsMobileDescription}</SheetDescription>
        </SheetHeader>
        {children}
      </SheetContent>
    </Sheet>
  );
}
