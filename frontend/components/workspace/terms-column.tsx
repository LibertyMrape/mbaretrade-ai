"use client";

import { FileJson, Info, LockKeyhole, LockKeyholeOpen } from "lucide-react";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import { currencySymbol, formatMoney, formatQuantity, groupThousands } from "@/lib/money";
import { isAgreed, type SessionView, type Terms } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { CurrencyTerm, Term } from "@/components/glossary";
import { useLanguage } from "@/components/language-provider";
import { useViewMode } from "@/components/view-mode";
import { downloadTranscriptJson } from "./exports";
import { standingOffers } from "./session-derived";

/**
 * "Terms on the table". Every number here is a public API field shown as-is, with its currency.
 * A deal is shown only when status === "agreed" and agreement is non-null.
 */
export function TermsColumn({ view, onShowReceipt }: { view: SessionView; onShowReceipt: () => void }) {
  const { mode } = useViewMode();
  const { t } = useLanguage();
  const detailed = mode === "detailed";
  const active = view.status === "active";
  const agreed = isAgreed(view) ? view.agreement : null;
  const { agent, you } = standingOffers(view);
  const s = view.scenario;

  return (
    <div className="flex flex-col gap-7 px-5 pt-6 pb-24 sm:px-6">
      {agreed ? (
        <section className="rounded-xl bg-deal-wash p-4">
          <h3 className="text-sm font-medium text-deal-text">{t.termsColumn.dealAgreed}</h3>
          <BigPrice terms={agreed} />
          <p className="tnum mt-1.5 text-sm text-muted-foreground">
            {formatQuantity(agreed.quantity, agreed.unit)},{" "}
            <span className="font-medium text-foreground">{formatMoney(agreed.total, agreed.currency)}</span>{" "}
            {t.common.inTotal}
          </p>
          <Button variant="outline" size="sm" className="mt-3 bg-card max-sm:h-11" onClick={onShowReceipt}>
            {t.termsColumn.viewReceipt}
          </Button>
        </section>
      ) : (
        <>
          <section>
            <h3 className="text-sm font-medium text-muted-foreground">
              {active ? t.termsColumn.agentOffer : t.termsColumn.agentLastOffer}
            </h3>
            {agent ? (
              <>
                <BigPrice terms={agent} large agentSide />
                <p className="tnum mt-1.5 text-sm">
                  <span className="font-medium">{formatMoney(agent.total, agent.currency)}</span>
                  <span className="text-muted-foreground">
                    {" "}
                    {formatTemplate(t.termsColumn.inTotalFor, { quantity: formatQuantity(agent.quantity, agent.unit) })}
                  </span>
                </p>
              </>
            ) : (
              <p className="mt-1 text-sm text-muted-foreground">{t.termsColumn.agentNoPriceYet}</p>
            )}
          </section>

          <section>
            <h3 className="text-sm font-medium text-muted-foreground">{t.termsColumn.yourLastOffer}</h3>
            {you ? (
              <>
                <p className="price mt-2 text-2xl text-you">
                  <span className="text-base font-medium">{currencySymbol(you.currency)}</span>
                  {groupThousands(you.unit_price)}
                  <span className="ml-2 text-sm font-normal tracking-normal text-muted-foreground">
                    <Term k="perUnit">{formatTemplate(t.common.perUnitPrefix, { unit: you.unit })}</Term>
                  </span>
                </p>
                <p className="tnum mt-1 text-sm">
                  <span className="font-medium">{formatMoney(you.total, you.currency)}</span>
                  <span className="text-muted-foreground">
                    {" "}
                    {formatTemplate(t.termsColumn.inTotalFor, { quantity: formatQuantity(you.quantity, you.unit) })}
                  </span>
                </p>
                {agent && agent.quantity !== you.quantity && (
                  <p className="mt-1 text-sm text-muted-foreground">{t.termsColumn.differentQuantities}</p>
                )}
              </>
            ) : (
              <p className="mt-1 text-sm text-muted-foreground">{t.termsColumn.youNoPriceYet}</p>
            )}
          </section>
        </>
      )}

      <Separator />
      <BindingNote view={view} />

      <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
        <span>
          {t.termsColumn.marketThisWeek}{" "}
          <span className="tnum text-foreground">
            {formatMoney(s.market_low, s.currency)} {t.common.to} {formatMoney(s.market_high, s.currency)}
          </span>{" "}
          {formatTemplate(t.common.perUnitPrefix, { unit: s.unit })}, <CurrencyTerm currency={s.currency} />
        </span>
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              type="button"
              className="rounded-full p-0.5 hover:text-foreground"
              aria-label={t.termsColumn.aboutMarketPrice}
            >
              <Info className="size-3.5" aria-hidden />
            </button>
          </TooltipTrigger>
          <TooltipContent className="max-w-64">{s.market_guide}</TooltipContent>
        </Tooltip>
      </p>

      {detailed && <TechnicalDetails view={view} />}
    </div>
  );
}

function BigPrice({ terms, large = false, agentSide = false }: { terms: Terms; large?: boolean; agentSide?: boolean }) {
  const { t } = useLanguage();
  return (
    <p className={cn("mt-2 flex flex-wrap items-baseline gap-x-2", agentSide && "text-agent")}>
      <span className={cn("price", large ? "text-price" : "text-price-sm")}>
        <span className={cn("font-medium", large ? "text-2xl" : "text-lg")}>{currencySymbol(terms.currency)}</span>
        {groupThousands(terms.unit_price)}
      </span>
      <span className="text-sm text-muted-foreground">
        <Term k="perUnit">{formatTemplate(t.common.perUnitPrefix, { unit: terms.unit })}</Term>
      </span>
    </p>
  );
}

function BindingNote({ view }: { view: SessionView }) {
  const { t } = useLanguage();
  const agreed = isAgreed(view);
  const noDeal = view.status === "ended_no_deal";
  const Icon = agreed ? LockKeyhole : LockKeyholeOpen;
  let title: React.ReactNode;
  let body: React.ReactNode;
  if (agreed) {
    title = (
      <>
        {t.termsColumn.bindingFinalBefore}
        <Term k="binding">{t.termsColumn.bindingWord}</Term>
        {t.termsColumn.bindingFinalAfter}
      </>
    );
    body = t.termsColumn.bindingFinalBody;
  } else if (noDeal) {
    title = t.termsColumn.noDealTitle;
    body = (
      <>
        {t.termsColumn.noDealBodyBefore}
        <Term k="walkAway">{t.termsColumn.walkAwayWord}</Term>.
      </>
    );
  } else if (view.status === "agreed") {
    title = t.termsColumn.closedTitle;
    body = t.termsColumn.closedBody;
  } else {
    title = (
      <>
        {t.termsColumn.notBindingBefore}
        <Term k="binding">{t.termsColumn.bindingWord.toLowerCase()}</Term>
        {t.termsColumn.notBindingAfter}
      </>
    );
    body = (
      <>
        {t.termsColumn.notBindingBodyBefore}
        <Term k="counter">{t.termsColumn.counterWord}</Term>
        {t.termsColumn.notBindingBodyMiddle}
        <Term k="walkAway">{t.termsColumn.walkAwayWord}</Term>
        {t.termsColumn.notBindingBodyAfter}
      </>
    );
  }
  return (
    <section className="flex gap-3">
      <span
        className={cn(
          "grid size-8 shrink-0 place-items-center rounded-full",
          agreed
            ? "bg-deal text-deal-foreground"
            : noDeal
              ? "bg-destructive/10 text-destructive"
              : "bg-muted text-muted-foreground",
        )}
      >
        <Icon className="size-4" aria-hidden />
      </span>
      <div>
        <h3 className={cn("text-sm font-medium", noDeal && "text-destructive")}>{title}</h3>
        <p className="mt-0.5 text-sm text-muted-foreground">{body}</p>
      </div>
    </section>
  );
}

/** Detailed view: engine, IDs, the full offer history and a raw JSON export. */
function TechnicalDetails({ view }: { view: SessionView }) {
  const { t } = useLanguage();
  const rows = view.transcript.map((e, i) => ({ e, n: i + 1 })).filter(({ e }) => e.terms !== null);
  const cur = currencySymbol(view.scenario.currency);
  return (
    <section className="flex flex-col gap-4">
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
        <dt className="text-muted-foreground">{t.termsColumn.engine}</dt>
        <dd className="font-mono text-xs leading-5">{view.mode}</dd>
        <dt className="text-muted-foreground">{t.termsColumn.status}</dt>
        <dd className="font-mono text-xs leading-5">{view.status}</dd>
        <dt className="text-muted-foreground">{t.termsColumn.agentRole}</dt>
        <dd className="font-mono text-xs leading-5">{view.agent_role}</dd>
        <dt className="text-muted-foreground">{t.termsColumn.serverTurn}</dt>
        <dd className="tnum font-mono text-xs leading-5">{view.turn}</dd>
        <dt className="text-muted-foreground">{t.termsColumn.session}</dt>
        <dd className="font-mono text-xs leading-5 break-all">{view.session_id}</dd>
        <dt className="text-muted-foreground">{t.termsColumn.stall}</dt>
        <dd className="font-mono text-xs leading-5">{view.scenario.id}</dd>
      </dl>

      <Accordion type="single" collapsible defaultValue="history" className="-mx-1">
        <AccordionItem value="history" className="border-y">
          <AccordionTrigger className="px-1 text-sm hover:no-underline">
            <span>
              {t.termsColumn.offerHistory} <span className="tnum font-normal text-muted-foreground">({rows.length})</span>
            </span>
          </AccordionTrigger>
          <AccordionContent className="px-1">
            {rows.length === 0 ? (
              <p className="text-sm text-muted-foreground">{t.termsColumn.noPricesYet}</p>
            ) : (
              <table className="tnum relative w-full text-sm">
                <caption className="sr-only">{t.termsColumn.offerHistoryCaption}</caption>
                <thead>
                  <tr className="border-b text-left text-xs text-muted-foreground">
                    <th scope="col" className="py-1.5 pr-2 font-medium">
                      {t.termsColumn.colTurn}
                    </th>
                    <th scope="col" className="py-1.5 pr-2 font-medium">
                      {t.termsColumn.colWho}
                    </th>
                    <th scope="col" className="py-1.5 pr-2 text-right font-medium">
                      {formatTemplate(t.termsColumn.colPrice, { currency: cur })}
                    </th>
                    <th scope="col" className="py-1.5 pr-2 text-right font-medium">
                      {t.termsColumn.colQty}
                    </th>
                    <th scope="col" className="py-1.5 text-right font-medium">
                      {formatTemplate(t.termsColumn.colTotal, { currency: cur })}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map(({ e, n }) => {
                    const rowTerms = e.terms!;
                    const agentRow = e.speaker === "agent";
                    return (
                      <tr key={e.message_id} className="border-b last:border-0">
                        <td className="py-2 pr-2 text-muted-foreground">{n}</td>
                        <td className="py-2 pr-2">
                          <span className={cn("font-medium", agentRow ? "text-agent" : "text-you")}>
                            {agentRow ? t.common.agent : t.common.you}
                          </span>
                          {e.action && (
                            <code className="ml-1.5 font-mono text-[10px] text-muted-foreground">{e.action}</code>
                          )}
                        </td>
                        <td className="py-2 pr-2 text-right">
                          {rowTerms.currency !== view.scenario.currency && (
                            <span className="text-muted-foreground">{rowTerms.currency} </span>
                          )}
                          {groupThousands(rowTerms.unit_price)}
                        </td>
                        <td className="py-2 pr-2 text-right">{rowTerms.quantity}</td>
                        <td className="py-2 text-right">{groupThousands(rowTerms.total)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </AccordionContent>
        </AccordionItem>
      </Accordion>

      <Button variant="outline" size="sm" className="self-start max-sm:h-11" onClick={() => downloadTranscriptJson(view)}>
        <FileJson aria-hidden /> {t.termsColumn.downloadJson}
      </Button>
    </section>
  );
}
