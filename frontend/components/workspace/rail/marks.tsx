import { cn } from "@/lib/utils";
import type { RailPoint, Side } from "./geometry";

/** Faint line showing how far a side has moved. */
export function Travel({ pts, y, x, side }: { pts: RailPoint[]; y: number; x: (c: number) => number; side: Side }) {
  if (pts.length < 2) return null;
  const xs = pts.map((p) => x(p.cents));
  return (
    <line
      x1={Math.min(...xs)}
      x2={Math.max(...xs)}
      y1={y}
      y2={y}
      className={side === "agent" ? "stroke-agent" : "stroke-you"}
      strokeWidth={2}
      opacity={0.4}
    />
  );
}

export function OldMarker({ p, y, cx, r }: { p: RailPoint; y: number; cx: number; r: number }) {
  const agent = p.side === "agent";
  return (
    <g transform={`translate(${cx}, ${y})`}>
      <circle r={r} className={cn("fill-card", agent ? "stroke-agent" : "stroke-you")} strokeWidth={1.5} />
      <text
        textAnchor="middle"
        dy="0.35em"
        className={cn("tnum", agent ? "fill-agent" : "fill-you")}
        style={{ font: "600 9px var(--font-sans)" }}
      >
        {p.turn}
      </text>
    </g>
  );
}

/** The latest marker on a lane. Keyed by side by the caller, so it slides to a new price. */
export function LatestMarker({ p, x, y, r, compact }: { p: RailPoint; x: number; y: number; r: number; compact: boolean }) {
  const agent = p.side === "agent";
  return (
    <g className="rail-slide" style={{ transform: `translate(${x}px, ${y}px)` }}>
      <circle r={r + 5} className={agent ? "fill-agent/15" : "fill-you/15"} />
      <circle r={r + 1} className={agent ? "fill-agent" : "fill-you"} />
      <text
        textAnchor="middle"
        dy="0.35em"
        className="tnum fill-background"
        style={{ font: `600 ${compact ? 9.5 : 10.5}px var(--font-sans)` }}
      >
        {p.turn}
      </text>
    </g>
  );
}

/** Big price over a short caption ("Agent asks", plus the total). */
export function PriceLabel({
  x,
  top,
  caption,
  price,
  side,
  compact,
  below = false,
}: {
  x: number;
  top: number;
  caption: string;
  price: string;
  side: Side;
  compact: boolean;
  below?: boolean;
}) {
  return (
    <span
      className={cn("rail-slide absolute flex text-center whitespace-nowrap", below ? "flex-col" : "flex-col-reverse")}
      style={{ top, left: 0, transform: `translateX(${x}px) translateX(-50%)` }}
    >
      <span className={cn("price", compact ? "text-xl" : "text-price-sm", side === "agent" ? "text-agent" : "text-you")}>
        {price}
      </span>
      <span className={cn("tnum text-xs text-muted-foreground", below ? "mt-1" : "mb-1")}>{caption}</span>
    </span>
  );
}
