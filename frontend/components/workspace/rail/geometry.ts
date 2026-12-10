// Pure geometry for the price rail. Every plotted value is a unit price that appears in a
// public API field (transcript terms or the agreement). The domain comes from those prices only.

import type { CSSProperties } from "react";
import { toCents } from "@/lib/money";
import type { SessionView, Terms } from "@/lib/types";

export type Side = "agent" | "you";

export interface RailPoint {
  id: string;
  /** 1-based transcript position, shown inside the marker. */
  turn: number;
  side: Side;
  cents: number;
  price: string;
}

export function collectPoints(view: SessionView): RailPoint[] {
  const out: RailPoint[] = [];
  view.transcript.forEach((e, i) => {
    if (!e.terms || e.terms.currency !== view.scenario.currency) return;
    const cents = toCents(e.terms.unit_price);
    if (cents === null) return;
    out.push({ id: e.message_id, turn: i + 1, side: e.speaker === "agent" ? "agent" : "you", cents, price: e.terms.unit_price });
  });
  return out;
}

export function termsCents(t: Terms | null, currency: string): number | null {
  if (!t || t.currency !== currency) return null;
  return toCents(t.unit_price);
}

function niceStep(span: number): number {
  const raw = Math.max(1, span / 4);
  const mag = 10 ** Math.floor(Math.log10(raw));
  for (const m of [1, 2, 2.5, 5, 10]) {
    const step = m * mag;
    if (step >= raw) return Math.max(1, Math.round(step));
  }
  return Math.max(1, Math.round(10 * mag));
}

/** Padded domain and round ticks, in cents, from the offered prices alone. */
export function priceDomain(values: number[]) {
  const hasData = values.length > 0;
  const vMin = hasData ? Math.min(...values) : 0;
  const vMax = hasData ? Math.max(...values) : 100;
  const pad = Math.max(Math.round((vMax - vMin) * 0.2), Math.round(vMax * 0.04), 5);
  const lo = Math.max(0, vMin - pad);
  const hi = vMax + pad;
  const step = niceStep(hi - lo);
  const ticks: number[] = [];
  for (let t = Math.ceil(lo / step) * step; t <= hi; t += step) ticks.push(t);
  return { hasData, lo, hi, ticks };
}

export interface RailLayout {
  compact: boolean;
  margin: number;
  topZone: number;
  agentY: number;
  axisY: number;
  youY: number;
  height: number;
  r: number;
}

export function railLayout(width: number, closed: boolean): RailLayout {
  const compact = width > 0 && width < 640;
  const topZone = closed ? (compact ? 92 : 100) : compact ? 52 : 66;
  const agentY = topZone + 14;
  const axisY = agentY + (compact ? 30 : 38);
  const youY = axisY + (compact ? 30 : 38);
  const height = youY + (closed ? 26 : compact ? 56 : 70);
  return { compact, margin: compact ? 14 : 24, topZone, agentY, axisY, youY, height, r: compact ? 8 : 10 };
}

/** Keep a centred label of half-width `half` inside the rail. */
export function clampX(px: number, half: number, width: number): number {
  return Math.min(Math.max(px, half), Math.max(half, width - half));
}

/**
 * Place a box near x without spilling out of the rail: hug the left edge in the first third,
 * the right edge in the last third, and centre on x in between.
 */
export function anchorAt(px: number, width: number, extra = ""): CSSProperties {
  if (px < width / 3) return { left: Math.max(0, px - 32), transform: extra || undefined };
  if (px > (2 * width) / 3) return { right: Math.max(0, width - px - 32), transform: extra || undefined };
  return { left: px, transform: `translateX(-50%) ${extra}`.trim() };
}
