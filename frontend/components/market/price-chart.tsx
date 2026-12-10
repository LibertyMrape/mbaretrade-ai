"use client";

import { Table2, LineChart as LineChartIcon } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { Button } from "@/components/ui/button";
import type { PricePoint } from "@/lib/market-client";
import {
  describeBand,
  formatMarketDate,
  formatMarketMoney,
  priceChartModel,
  type FairPriceBand,
  type MarketCurrency,
} from "@/lib/market-view";
import { cn } from "@/lib/utils";

const MARGIN = { top: 12, right: 40, bottom: 28, left: 72 };
const HEIGHT = 260;

type Focus = { kind: "point"; index: number } | { kind: "band" };

/**
 * Recorded price history (one line) with the model's fair-price band drawn as a range on its date.
 * One price axis, one time axis. Hover or arrow keys move a crosshair; a table view holds every value.
 */
export function PriceChart({
  points,
  band,
  currency,
  unit,
  busy,
}: {
  points: PricePoint[];
  band: FairPriceBand | null;
  currency: MarketCurrency;
  unit: string;
  busy?: boolean;
}) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(640);
  const [focus, setFocus] = useState<Focus | null>(null);
  const [asTable, setAsTable] = useState(false);
  const titleId = useId();
  const descId = useId();

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => setWidth(Math.max(280, Math.floor(entry.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const innerW = width - MARGIN.left - MARGIN.right;
  const innerH = HEIGHT - MARGIN.top - MARGIN.bottom;
  const model = useMemo(
    () => priceChartModel(points, band, { width: innerW, height: innerH, currency, unit }),
    [points, band, innerW, innerH, currency, unit],
  );
  const bandText = band ? describeBand(band) : null;

  // Every position the crosshair can stop at, left to right.
  const stops: { focus: Focus; x: number }[] = useMemo(() => {
    if (!model) return [];
    const s: { focus: Focus; x: number }[] = model.points.map((p, index) => ({ focus: { kind: "point", index }, x: p.x }));
    if (model.band) s.push({ focus: { kind: "band" }, x: model.band.x });
    return s;
  }, [model]);

  if (!model) {
    return (
      <div className="grid h-[260px] place-items-center rounded-lg border border-dashed text-sm text-muted-foreground">
        No price history for this choice yet.
      </div>
    );
  }

  const onPointerMove = (e: PointerEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width) * width - MARGIN.left;
    let best = stops[0];
    for (const s of stops) if (Math.abs(s.x - x) < Math.abs(best.x - x)) best = s;
    setFocus(best?.focus ?? null);
  };

  const stopIndex = focus
    ? stops.findIndex((s) => (s.focus.kind === "band" ? focus.kind === "band" : focus.kind === "point" && s.focus.index === focus.index))
    : -1;

  const onKeyDown = (e: KeyboardEvent<SVGSVGElement>) => {
    if (!stops.length) return;
    let next = stopIndex;
    if (e.key === "ArrowRight") next = Math.min(stops.length - 1, stopIndex + 1);
    else if (e.key === "ArrowLeft") next = stopIndex < 0 ? stops.length - 1 : Math.max(0, stopIndex - 1);
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = stops.length - 1;
    else if (e.key === "Escape") return setFocus(null);
    else return;
    e.preventDefault();
    setFocus(stops[next].focus);
  };

  const linePath = model.points.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  const last = model.points[model.points.length - 1];
  const bandW = 16;

  const focusX = stopIndex >= 0 ? stops[stopIndex].x : null;
  const tooltip =
    focus?.kind === "point"
      ? { title: formatMarketDate(model.points[focus.index].on), value: formatMarketMoney(model.points[focus.index].price, currency), sub: `Recorded price per ${unit}` }
      : focus?.kind === "band" && band && bandText
        ? { title: `${formatMarketDate(band.on)} · forecast`, value: bandText.range, sub: `Middle ${formatMarketMoney(band.mid, currency)} · ${bandText.coverage} range · model estimate` }
        : null;

  // x-axis labels: first and last history dates, plus the forecast date.
  const xLabels: { x: number; text: string; anchor: "start" | "middle" | "end" }[] = [];
  if (model.points.length) xLabels.push({ x: model.points[0].x, text: formatMarketDate(model.points[0].on), anchor: "start" });
  if (model.points.length > 1 && (!model.band || model.band.x - last.x > 90)) {
    xLabels.push({ x: last.x, text: formatMarketDate(last.on), anchor: "middle" });
  }
  if (model.band && band) xLabels.push({ x: model.band.x, text: formatMarketDate(band.on), anchor: "end" });

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground" aria-label="Legend">
          <li className="flex items-center gap-1.5">
            <span className="h-0.5 w-4 rounded-full bg-primary" aria-hidden />
            Recorded prices
          </li>
          {band && bandText && (
            <li className="flex items-center gap-1.5">
              <span className="h-3 w-2.5 rounded-[3px] border border-dashed border-primary bg-primary/15" aria-hidden />
              Forecast fair-price range ({bandText.coverage})
            </li>
          )}
        </ul>
        <Button variant="ghost" size="sm" onClick={() => setAsTable((v) => !v)} aria-pressed={asTable}>
          {asTable ? <LineChartIcon aria-hidden /> : <Table2 aria-hidden />}
          {asTable ? "Show chart" : "Show as table"}
        </Button>
      </div>

      <div ref={wrapRef} className={cn("relative transition-opacity", busy && "opacity-50")}>
        {asTable ? (
          <div className="max-h-[320px] overflow-auto rounded-lg border">
            <table className="w-full text-sm">
              <caption className="sr-only">Price history and forecast, {currency} per {unit}</caption>
              <thead className="sticky top-0 bg-muted text-left text-xs text-muted-foreground">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">Date</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Price per {unit}</th>
                  <th scope="col" className="px-3 py-2 font-medium">Kind</th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {model.points.map((p) => (
                  <tr key={p.on} className="border-t">
                    <td className="px-3 py-1.5">{formatMarketDate(p.on)}</td>
                    <td className="px-3 py-1.5 text-right">{formatMarketMoney(p.price, currency)}</td>
                    <td className="px-3 py-1.5 text-muted-foreground">Recorded</td>
                  </tr>
                ))}
                {band && bandText && (
                  <tr className="border-t bg-accent/40">
                    <td className="px-3 py-1.5">{formatMarketDate(band.on)}</td>
                    <td className="px-3 py-1.5 text-right">{bandText.range.replace(` per ${band.unit}`, "")}</td>
                    <td className="px-3 py-1.5 text-muted-foreground">Model estimate, not advice</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        ) : (
          <>
            <svg
              role="img"
              aria-labelledby={titleId}
              aria-describedby={descId}
              tabIndex={0}
              width={width}
              height={HEIGHT}
              viewBox={`0 0 ${width} ${HEIGHT}`}
              className="block max-w-full touch-pan-y rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
              onPointerMove={onPointerMove}
              onPointerLeave={() => setFocus(null)}
              onKeyDown={onKeyDown}
              onBlur={() => setFocus(null)}
            >
              <title id={titleId}>{`Price history${band ? " and forecast band" : ""}, ${currency} per ${unit}`}</title>
              <desc id={descId}>
                {`${model.points.length} recorded prices${last ? `, latest ${last.label}` : ""}.${bandText ? ` ${bandText.sentence} ${bandText.caption}` : ""} Use the left and right arrow keys to read each value.`}
              </desc>
              <g transform={`translate(${MARGIN.left},${MARGIN.top})`}>
                {model.ticks.map((t) => (
                  <g key={t.label}>
                    <line x1={0} x2={innerW} y1={t.y} y2={t.y} className="stroke-border" strokeWidth={1} />
                    <text x={-10} y={t.y} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-[11px] tabular-nums">
                      {t.label}
                    </text>
                  </g>
                ))}
                {xLabels.map((l) => (
                  <text key={`${l.text}-${l.anchor}`} x={l.x} y={innerH + 20} textAnchor={l.anchor} className="fill-muted-foreground text-[11px]">
                    {l.text}
                  </text>
                ))}

                {model.band && last && (
                  <line
                    x1={last.x}
                    y1={last.y}
                    x2={model.band.x}
                    y2={model.band.yMid}
                    className="stroke-primary"
                    strokeWidth={1.5}
                    strokeDasharray="4 4"
                    opacity={0.6}
                  />
                )}
                {linePath && (
                  <path d={linePath} fill="none" className="stroke-primary" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
                )}
                {last && <circle cx={last.x} cy={last.y} r={4} className="fill-primary stroke-background" strokeWidth={2} />}

                {model.band && (
                  <g>
                    <rect
                      x={model.band.x - bandW / 2}
                      y={model.band.yHigh}
                      width={bandW}
                      height={Math.max(2, model.band.yLow - model.band.yHigh)}
                      rx={4}
                      className="fill-primary/15 stroke-primary"
                      strokeWidth={1.5}
                      strokeDasharray="3 3"
                    />
                    <line
                      x1={model.band.x - bandW / 2 - 3}
                      x2={model.band.x + bandW / 2 + 3}
                      y1={model.band.yMid}
                      y2={model.band.yMid}
                      className="stroke-primary"
                      strokeWidth={2}
                      strokeLinecap="round"
                    />
                  </g>
                )}

                {focusX !== null && (
                  <g pointerEvents="none">
                    <line x1={focusX} x2={focusX} y1={0} y2={innerH} className="stroke-foreground/40" strokeWidth={1} />
                    {focus?.kind === "point" && (
                      <circle
                        cx={model.points[focus.index].x}
                        cy={model.points[focus.index].y}
                        r={5}
                        className="fill-primary stroke-background"
                        strokeWidth={2}
                      />
                    )}
                  </g>
                )}
              </g>
            </svg>
            {tooltip && focusX !== null && (
              <div
                role="status"
                className="pointer-events-none absolute top-2 z-10 grid min-w-40 gap-0.5 rounded-lg border bg-popover px-3 py-2 text-popover-foreground shadow-md"
                style={
                  focusX + MARGIN.left > width / 2
                    ? { right: width - (focusX + MARGIN.left) + 12 }
                    : { left: focusX + MARGIN.left + 12 }
                }
              >
                <span className="text-sm font-semibold tabular-nums">{tooltip.value}</span>
                <span className="text-xs text-muted-foreground">{tooltip.title}</span>
                <span className="text-xs text-muted-foreground">{tooltip.sub}</span>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
