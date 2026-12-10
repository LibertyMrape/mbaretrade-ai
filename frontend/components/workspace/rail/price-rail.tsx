"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import { formatMoney, formatQuantity, fromCents, offerGap } from "@/lib/money";
import { isAgreed, type SessionView, type Terms } from "@/lib/types";
import { useLanguage } from "@/components/language-provider";
import { opponentRole } from "../labels";
import { standingOffers } from "../session-derived";
import { anchorAt, clampX, collectPoints, priceDomain, railLayout, termsCents, type RailPoint } from "./geometry";
import { LatestMarker, OldMarker, PriceLabel, Travel } from "./marks";

/**
 * The price rail: the one bold element. It plots ONLY unit prices from public API fields
 * (transcript terms, current offers, the agreement). Nothing here estimates the agent's limit.
 */

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      const w = Math.round(entries[0]?.contentRect.width ?? 0);
      setWidth((prev) => (prev === w ? prev : w));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width] as const;
}

export function PriceRail({ view, status }: { view: SessionView; status: ReactNode }) {
  const { t } = useLanguage();
  const [boxRef, width] = useWidth<HTMLDivElement>();
  const titleId = useId();
  const descId = useId();

  const s = view.scenario;
  const agentRole = view.agent_role;
  const youRole = opponentRole(agentRole);

  const points = collectPoints(view);
  const agentPts = points.filter((p) => p.side === "agent");
  const youPts = points.filter((p) => p.side === "you");
  const agentLast = agentPts.at(-1) ?? null;
  const youLast = youPts.at(-1) ?? null;

  const agreed = isAgreed(view) ? view.agreement : null;
  const agreedCents = agreed ? termsCents(agreed, s.currency) : null;
  const noDeal = view.status === "ended_no_deal";
  const closed = agreed !== null || noDeal;

  const standing = standingOffers(view);
  const gap = offerGap(standing.agent, standing.you);
  const gapA = termsCents(standing.agent, s.currency);
  const gapY = termsCents(standing.you, s.currency);

  const { hasData, lo, hi, ticks } = priceDomain([
    ...points.map((p) => p.cents),
    ...(agreedCents !== null ? [agreedCents] : []),
  ]);
  const L = railLayout(width, closed);
  const x = (c: number) => L.margin + ((c - lo) / (hi - lo)) * Math.max(1, width - 2 * L.margin);
  const endMid =
    gapA !== null && gapY !== null
      ? (x(gapA) + x(gapY)) / 2
      : agentLast && youLast
        ? (x(agentLast.cents) + x(youLast.cents)) / 2
        : width / 2;

  const captionFor = (who: string, terms: Terms | null): string =>
    terms
      ? formatTemplate(t.priceRail.captionFor, {
          who,
          total: formatMoney(terms.total, terms.currency),
          quantity: terms.quantity,
        })
      : who;

  const list = (pts: RailPoint[]) =>
    pts.length ? pts.map((p) => formatMoney(p.price, s.currency)).join(", ") : t.priceRail.noneYet;
  const summary = [
    formatTemplate(t.priceRail.summaryUnitPrices, { currency: s.currency, unit: s.unit }),
    formatTemplate(t.priceRail.summaryAgentPrices, { prices: list(agentPts) }),
    formatTemplate(t.priceRail.summaryYourPrices, { prices: list(youPts) }),
    agreed
      ? formatTemplate(t.priceRail.summaryAgreed, {
          unitPrice: formatMoney(agreed.unit_price, agreed.currency),
          unit: agreed.unit,
          quantity: formatQuantity(agreed.quantity, agreed.unit),
          total: formatMoney(agreed.total, agreed.currency),
        })
      : noDeal
        ? gap && gap.signedCents !== 0
          ? formatTemplate(t.priceRail.summaryNoDealApart, { gap: formatMoney(gap.unitGap, gap.currency) })
          : t.priceRail.summaryNoDeal
        : gap
          ? gap.signedCents === 0
            ? t.priceRail.summarySamePrice
            : formatTemplate(t.priceRail.summaryApart, { gap: formatMoney(gap.unitGap, gap.currency) })
          : "",
  ]
    .filter(Boolean)
    .join(" ");
  const gapText = gap
    ? gap.signedCents === 0
      ? t.priceRail.samePrice
      : formatTemplate(t.priceRail.apartPerUnit, { gap: formatMoney(gap.unitGap, gap.currency) })
    : null;

  return (
    <figure className="overflow-x-clip border-b bg-card px-4 pt-4 pb-2 sm:px-6">
      <figcaption className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="text-sm font-medium">
            {s.item}
            <span className="font-normal text-muted-foreground">
              {formatTemplate(t.priceRail.pricePerIn, { unit: s.unit, currency: s.currency })}
            </span>
          </span>
          {status}
        </span>
        <span className="flex items-center gap-4 text-xs text-muted-foreground" aria-hidden>
          <span className="inline-flex items-center gap-1.5">
            <span className="size-2.5 rounded-full bg-agent" />
            {agentRole === "seller" ? t.common.agentSells : t.common.agentBuys}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="size-2.5 rounded-full bg-you" />
            {youRole === "seller" ? t.common.youSell : t.common.youBuy}
          </span>
        </span>
      </figcaption>

      <div ref={boxRef} className="relative mt-1 w-full" style={{ height: width ? L.height : 140 }}>
        {width > 0 && (
          <>
            <svg
              width={width}
              height={L.height}
              viewBox={`0 0 ${width} ${L.height}`}
              role="img"
              aria-labelledby={titleId}
              aria-describedby={descId}
              className="block overflow-visible"
            >
              <title id={titleId}>{t.priceRail.svgTitle}</title>
              <desc id={descId}>{hasData ? summary : t.priceRail.noPricesYet}</desc>

              {[L.agentY, L.youY].map((y) => (
                <line key={y} x1={L.margin} x2={width - L.margin} y1={y} y2={y} className="stroke-border" strokeDasharray="2 4" />
              ))}
              <line
                x1={L.margin}
                x2={width - L.margin}
                y1={L.axisY}
                y2={L.axisY}
                className="stroke-foreground/70"
                strokeWidth={1.5}
                strokeDasharray={hasData ? undefined : "4 6"}
              />
              {hasData &&
                ticks.map((tick) => (
                  <line key={tick} x1={x(tick)} x2={x(tick)} y1={L.axisY - 3} y2={L.axisY + 3} className="stroke-foreground/70" strokeWidth={1.5} />
                ))}

              <Travel pts={agentPts} y={L.agentY} x={x} side="agent" />
              <Travel pts={youPts} y={L.youY} x={x} side="you" />

              {gap && gapA !== null && gapY !== null && gap.signedCents !== 0 && !agreed && (
                <g fill="none" strokeWidth={1.5} className={noDeal ? "stroke-destructive" : "stroke-foreground/50"}>
                  <line x1={x(gapA)} x2={x(gapA)} y1={L.agentY} y2={L.axisY} strokeDasharray="2 3" />
                  <line x1={x(gapY)} x2={x(gapY)} y1={L.axisY} y2={L.youY} strokeDasharray="2 3" />
                  <rect
                    x={Math.min(x(gapA), x(gapY))}
                    y={L.axisY - 3}
                    width={Math.abs(x(gapA) - x(gapY))}
                    height={6}
                    rx={3}
                    stroke="none"
                    className={noDeal ? "fill-destructive/25" : "fill-foreground/15"}
                  />
                </g>
              )}

              {agentPts.slice(0, -1).map((p) => (
                <OldMarker key={p.id} p={p} y={L.agentY} cx={x(p.cents)} r={L.r - 2} />
              ))}
              {youPts.slice(0, -1).map((p) => (
                <OldMarker key={p.id} p={p} y={L.youY} cx={x(p.cents)} r={L.r - 2} />
              ))}
              {agentLast && (
                <LatestMarker key="agent-latest" p={agentLast} x={x(agentLast.cents)} y={L.agentY} r={L.r} compact={L.compact} />
              )}
              {youLast && (
                <LatestMarker key="you-latest" p={youLast} x={x(youLast.cents)} y={L.youY} r={L.r} compact={L.compact} />
              )}

              {agreedCents !== null && (
                <g>
                  <line x1={x(agreedCents)} x2={x(agreedCents)} y1={L.topZone - 4} y2={L.youY} className="stroke-foreground" strokeWidth={1.5} />
                  <circle cx={x(agreedCents)} cy={L.axisY} r={6} className="fill-deal stroke-foreground" strokeWidth={1.5} />
                </g>
              )}

              {noDeal && (
                <g transform={`translate(${endMid}, ${L.axisY})`} className="stroke-destructive" strokeWidth={2.5} strokeLinecap="round">
                  <line x1={0} x2={0} y1={L.topZone - 4 - L.axisY} y2={-11} strokeWidth={1.5} />
                  <circle r={10} className="fill-card" />
                  <line x1={-4.5} x2={4.5} y1={-4.5} y2={4.5} />
                  <line x1={4.5} x2={-4.5} y1={-4.5} y2={4.5} />
                </g>
              )}
            </svg>

            {/* Visible labels as HTML so they scale with the user's font size. Hidden from AT: the SVG summary covers them. */}
            <div aria-hidden className="pointer-events-none absolute inset-0">
              {hasData &&
                ticks.map((tick, i) =>
                  L.compact && ticks.length > 3 && i % 2 === 1 ? null : (
                    <span
                      key={tick}
                      className="tnum absolute text-micro text-muted-foreground"
                      style={{ top: L.axisY + 6, left: 0, transform: `translateX(${clampX(x(tick), 24, width)}px) translateX(-50%)` }}
                    >
                      {formatMoney(fromCents(tick), s.currency)}
                    </span>
                  ),
                )}

              {!hasData && (
                <p className="absolute inset-x-0 text-center text-sm text-muted-foreground" style={{ top: L.axisY - 30 }}>
                  {t.priceRail.emptyPrompt}
                </p>
              )}

              {agentLast && !closed && (
                <PriceLabel
                  x={clampX(x(agentLast.cents), L.compact ? 88 : 96, width)}
                  top={L.agentY - L.r - (L.compact ? 44 : 54)}
                  caption={captionFor(agentRole === "seller" ? t.common.agentAsks : t.common.agentOffers, standing.agent)}
                  price={formatMoney(agentLast.price, s.currency)}
                  side="agent"
                  compact={L.compact}
                />
              )}
              {youLast && !closed && (
                <PriceLabel
                  x={clampX(x(youLast.cents), L.compact ? 88 : 96, width)}
                  top={L.youY + L.r + 4}
                  caption={captionFor(youRole === "seller" ? t.common.youAsk : t.common.youOffer, standing.you)}
                  price={formatMoney(youLast.price, s.currency)}
                  side="you"
                  compact={L.compact}
                  below
                />
              )}

              {gapText && !closed && gapA !== null && gapY !== null && (
                <span
                  className="tnum absolute rounded-full border bg-card px-2.5 py-0.5 text-xs font-medium whitespace-nowrap shadow-xs"
                  style={{
                    top: L.axisY - 12,
                    left: 0,
                    transform: `translateX(${clampX((x(gapA) + x(gapY)) / 2, 80, width)}px) translateX(-50%)`,
                  }}
                >
                  {gapText}
                  {gap && !gap.sameQuantity && (
                    <span className="font-normal text-muted-foreground">{t.priceRail.differentQuantities}</span>
                  )}
                </span>
              )}

              {agreed && agreedCents !== null && L.compact && (
                // Phones: a flat one-line stamp that sits above the markers. Quantity and total are in
                // the Terms bar right below the rail.
                <div
                  className="absolute rounded-md bg-deal px-2.5 py-1 text-deal-foreground shadow-[0_6px_16px_-8px_rgb(4_105_76/0.55)]"
                  style={{ top: 0, ...anchorAt(x(agreedCents), width) }}
                >
                  <p className="tnum text-sm font-semibold whitespace-nowrap">
                    {formatTemplate(t.priceRail.dealAgreedAt, { price: formatMoney(agreed.unit_price, agreed.currency) })}
                  </p>
                </div>
              )}

              {agreed && agreedCents !== null && !L.compact && (
                <div
                  className="absolute rounded-lg bg-deal px-3.5 py-2 text-deal-foreground shadow-[0_8px_24px_-10px_rgb(4_105_76/0.55)]"
                  style={{ top: 4, ...anchorAt(x(agreedCents), width, "rotate(-1.5deg)") }}
                >
                  <p className="text-xs font-semibold">{t.priceRail.dealAgreed}</p>
                  <p className="price text-price-sm whitespace-nowrap sm:text-[2.25rem]">
                    {formatMoney(agreed.unit_price, agreed.currency)}
                  </p>
                  <p className="tnum text-xs font-medium sm:whitespace-nowrap">
                    {formatQuantity(agreed.quantity, agreed.unit)}, {formatMoney(agreed.total, agreed.currency)}{" "}
                    {t.common.inTotal}
                  </p>
                </div>
              )}

              {noDeal && (
                <div
                  className="absolute rounded-lg border border-destructive/40 bg-card px-3.5 py-2 shadow-xs"
                  style={{ top: L.compact ? 8 : 12, ...anchorAt(endMid, width) }}
                >
                  <p className="text-lg font-semibold tracking-tight text-destructive">{t.priceRail.noDeal}</p>
                  <p className="tnum text-xs whitespace-nowrap text-muted-foreground">
                    {gap && gap.signedCents !== 0
                      ? formatTemplate(t.priceRail.endedApart, { gap: formatMoney(gap.unitGap, gap.currency) })
                      : t.priceRail.negotiationEnded}
                  </p>
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </figure>
  );
}
