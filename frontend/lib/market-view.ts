// Pure view-model helpers for the Market Intelligence, Logistics and SMS screens.
//
// Self-contained on purpose (no runtime imports) so `node --test` can load it directly.
// Money arrives as decimal strings and is shown exactly as sent, in the currency it was sent in.
// USD and ZiG are never converted or mixed (ADR-0003). Nothing here touches a reservation price.

export type MarketCurrency = "USD" | "ZiG";

const MONEY_RE = /^(-?)(\d+)(?:\.(\d{1,2}))?$/;

/** "1234.5" + USD -> "US$1,234.50"; "139.12" + ZiG -> "ZiG 139.12". Display only. */
export function formatMarketMoney(value: string, currency: MarketCurrency): string {
  const m = MONEY_RE.exec(value.trim());
  if (!m) return "—";
  const [, sign, whole, frac = ""] = m;
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const amount = `${sign}${grouped}.${frac.padEnd(2, "0")}`;
  return currency === "USD" ? `US$${amount}` : `ZiG ${amount}`;
}

/** Shown wherever a model number appears. Never removed, never shortened. */
export const MODEL_DISCLAIMER = "Model estimate, not advice. Check the market before you trade.";

/** A fair-price band as the API sends it (money as decimal strings). Advisory only, never a limit. */
export interface FairPriceBand {
  commodity: string;
  market: string;
  unit: string;
  currency: MarketCurrency;
  /** ISO date (YYYY-MM-DD) the band is for. */
  on: string;
  low: string;
  mid: string;
  high: string;
  /** Nominal coverage of [low, high] as a decimal string in (0, 1), e.g. "0.80". */
  coverage: string;
  model_version: string;
  provenance: string;
  basis: "modelled";
  /** Last recorded price the band rests on, or null when none exists. */
  anchor_observed_on: string | null;
  anchor_age_days: number | null;
  /** True when the anchor is older than the backend's 45-day rule (or missing). */
  stale: boolean;
  disclaimer: string;
}

/** "0.80" -> "80%", "0.875" -> "87.5%". Anything outside (0, 1) -> "—". */
export function formatCoverage(value: string): string {
  if (!/^0?\.\d+$/.test(value.trim())) return "—";
  const digits = value.trim().split(".")[1].padEnd(2, "0");
  const whole = String(Number(digits.slice(0, 2)));
  const rest = digits.slice(2).replace(/0+$/, "");
  if (whole === "0" && !rest) return "—";
  return rest ? `${whole}.${rest}%` : `${whole}%`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-12-10" -> "10 Dec 2026". Timezone-free; unknown shapes are returned unchanged. */
export function formatMarketDate(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso;
  const month = MONTHS[Number(m[2]) - 1];
  if (!month) return iso;
  return `${Number(m[3])} ${month} ${m[1]}`;
}

export interface BandDisplay {
  range: string;
  /** "Based on prices recorded up to 15 Nov 2026" or "No recorded price anchors this range". */
  anchor: string;
  mid: string;
  coverage: string;
  sentence: string;
  caption: string;
  provenance: string;
}

export function describeBand(band: FairPriceBand): BandDisplay {
  const low = formatMarketMoney(band.low, band.currency);
  const mid = formatMarketMoney(band.mid, band.currency);
  const high = formatMarketMoney(band.high, band.currency);
  const coverage = formatCoverage(band.coverage);
  const anchor = band.anchor_observed_on
    ? `Based on prices recorded up to ${formatMarketDate(band.anchor_observed_on)}`
    : "No recorded price anchors this range";
  return {
    range: `${low} – ${high} per ${band.unit}`,
    anchor,
    mid: `${mid} per ${band.unit}`,
    coverage,
    sentence: `Fair price range ${low} – ${high} per ${band.unit} (${coverage} range), middle ${mid}, for ${band.market} on ${formatMarketDate(band.on)}. ${anchor}.`,
    caption: MODEL_DISCLAIMER,
    provenance: `Source: ${band.provenance} · model ${band.model_version}`,
  };
}

/** A single plain-text SMS. */
export const SMS_LIMIT = 160;
/** A single SMS that needs Unicode (emoji, curly quotes, ...) fits only 70 characters. */
export const SMS_UNICODE_LIMIT = 70;

export interface SmsCount {
  chars: number;
  limit: number;
  remaining: number;
  over: boolean;
  unicode: boolean;
  label: string;
}

/** Plain printable ASCII plus line breaks is treated as fitting the GSM 7-bit alphabet. */
const GSM_SAFE = /^[\x20-\x7E\r\n]*$/;

export function smsCounter(text: string): SmsCount {
  const chars = [...text].length;
  const unicode = !GSM_SAFE.test(text);
  const limit = unicode ? SMS_UNICODE_LIMIT : SMS_LIMIT;
  return { chars, limit, remaining: limit - chars, over: chars > limit, unicode, label: `${chars}/${limit}` };
}

/** Logistics figures come from a model of Mbare arrivals, never from sensors or live traffic. */
export const MODELLED_LABEL = "Modelled, not measured";

export type CongestionLevel = "low" | "medium" | "high";

export interface ArrivalSlot {
  /** "HH:MM", local market time. */
  start: string;
  end: string;
  /** Modelled congestion in [0, 1] as a decimal string, e.g. "0.25". */
  congestion_index: string;
  /** Ranking score (lower is better), decimal string. */
  score: string;
  perishability: string;
  reasons: string[];
  basis: "modelled";
}

const CONGESTION_WORDS: Record<CongestionLevel, string> = { low: "light", medium: "moderate", high: "heavy" };

/** Below 1/3 low, below 2/3 medium, otherwise high. */
export function congestionLevel(index: string): CongestionLevel {
  const n = Number(index);
  return n < 1 / 3 ? "low" : n < 2 / 3 ? "medium" : "high";
}

export interface SlotDisplay {
  time: string;
  level: CongestionLevel;
  congestion: string;
  badge: string;
  /** "Best" for the first (lowest score) slot, then "Option 2", "Option 3", ... */
  rank: string;
  recommended: boolean;
  ariaLabel: string;
}

/** `index` is the slot's position in the server's ranking (0 = best). */
export function describeSlot(slot: ArrivalSlot, index: number): SlotDisplay {
  const time = `${slot.start}–${slot.end}`;
  const level = congestionLevel(slot.congestion_index);
  const word = CONGESTION_WORDS[level];
  const detail = `congestion (index ${slot.congestion_index}, modelled)`;
  const best = index === 0;
  return {
    time,
    level,
    congestion: `${word[0].toUpperCase()}${word.slice(1)} ${detail}`,
    badge: MODELLED_LABEL,
    rank: best ? "Best" : `Option ${index + 1}`,
    recommended: best,
    ariaLabel: `Option ${index + 1}${best ? ", best" : ""}: ${time}, ${word} ${detail}. ${MODELLED_LABEL}.`,
  };
}

// ---------------------------------------------------------------------------
// Price chart geometry (display only: pixel positions, never money arithmetic)
// ---------------------------------------------------------------------------

/** Integer cents from a <=2dp decimal string, or null. */
function toCents(value: string): number | null {
  const m = MONEY_RE.exec(value.trim());
  if (!m) return null;
  const [, sign, whole, frac = ""] = m;
  const c = Number(whole) * 100 + Number(frac.padEnd(2, "0"));
  return sign === "-" ? -c : c;
}

function centsToMoney(c: number): string {
  const sign = c < 0 ? "-" : "";
  const abs = Math.abs(Math.round(c));
  return `${sign}${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}

/** Round gridline values (in cents) covering [min, max], about `count` steps of 1/2/5 x 10^k cents. */
export function niceTicksCents(min: number, max: number, count: number): number[] {
  let lo = min;
  let hi = max;
  if (lo === hi) {
    const pad = Math.max(Math.round(Math.abs(lo) * 0.1), 1);
    lo -= pad;
    hi += pad;
  }
  const raw = (hi - lo) / Math.max(count, 1);
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = Math.max(1, [1, 2, 5, 10].map((f) => f * mag).find((s) => s >= raw) ?? 10 * mag);
  const first = Math.floor(lo / step) * step;
  const last = Math.ceil(hi / step) * step;
  const ticks: number[] = [];
  for (let v = first; v <= last + step / 2; v += step) ticks.push(Math.round(v));
  return ticks;
}

function dayNumber(iso: string): number {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  return m ? Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])) / 86_400_000 : NaN;
}

export interface ChartPoint {
  on: string;
  price: string;
  x: number;
  y: number;
  /** "1 Nov 2026: US$0.50 per kg" for tooltips and screen readers. */
  label: string;
}

export interface PriceChartModel {
  width: number;
  height: number;
  ticks: { y: number; label: string }[];
  points: ChartPoint[];
  band: { x: number; yLow: number; yMid: number; yHigh: number } | null;
}

/**
 * Lay out a price history line and an optional forecast band on one price axis and one time axis.
 * Returns null when there is nothing to draw. Points must be in one currency (the client enforces it).
 */
export function priceChartModel(
  points: { observed_on: string; price: string }[],
  band: FairPriceBand | null,
  opts: { width: number; height: number; currency?: MarketCurrency; unit?: string },
): PriceChartModel | null {
  const currency = band?.currency ?? opts.currency ?? "USD";
  const unit = band?.unit ?? opts.unit ?? "unit";
  const usable = points
    .map((p) => ({ on: p.observed_on, price: p.price }))
    .filter((p) => toCents(p.price) !== null && !Number.isNaN(dayNumber(p.on)));
  if (usable.length === 0 && !band) return null;

  const cents = usable.map((p) => toCents(p.price) as number);
  const bandCents = band ? [toCents(band.low), toCents(band.mid), toCents(band.high)] : [];
  const all = [...cents, ...(bandCents.filter((c) => c !== null) as number[])];
  const ticksC = niceTicksCents(Math.min(...all), Math.max(...all), 4);
  const lo = ticksC[0];
  const hi = ticksC[ticksC.length - 1];
  const y = (c: number) => opts.height - ((c - lo) / (hi - lo || 1)) * opts.height;

  const days = usable.map((p) => dayNumber(p.on));
  if (band && !Number.isNaN(dayNumber(band.on))) days.push(dayNumber(band.on));
  const d0 = Math.min(...days);
  const d1 = Math.max(...days);
  const x = (d: number) => (d1 === d0 ? opts.width / 2 : ((d - d0) / (d1 - d0)) * opts.width);

  return {
    width: opts.width,
    height: opts.height,
    ticks: ticksC.map((c) => ({ y: y(c), label: formatMarketMoney(centsToMoney(c), currency) })),
    points: usable.map((p, i) => ({
      on: p.on,
      price: p.price,
      x: x(dayNumber(p.on)),
      y: y(cents[i]),
      label: `${formatMarketDate(p.on)}: ${formatMarketMoney(p.price, currency)} per ${unit}`,
    })),
    band:
      band && bandCents.every((c) => c !== null)
        ? {
            x: x(dayNumber(band.on)),
            yLow: y(bandCents[0] as number),
            yMid: y(bandCents[1] as number),
            yHigh: y(bandCents[2] as number),
          }
        : null,
  };
}

// ---------------------------------------------------------------------------
// Catalogue pickers: only offer combinations that actually have a price series
// ---------------------------------------------------------------------------

export interface CatalogueItem {
  commodity: string;
  market: string;
  unit: string;
  currency: MarketCurrency;
}

export interface CatalogueWanted {
  commodity: string;
  market: string;
  currency: MarketCurrency;
}

export interface CatalogueChoices {
  commodities: string[];
  /** Markets that carry the selected commodity. */
  markets: string[];
  /** Both currencies, flagged by whether the selected commodity + market has a series in them. */
  currencies: { currency: MarketCurrency; available: boolean }[];
  /** The wanted choice where it exists, otherwise the nearest valid one; null for an empty catalogue. */
  selection: (CatalogueWanted & { unit: string }) | null;
}

const CURRENCIES: MarketCurrency[] = ["USD", "ZiG"];
const sortedUnique = (xs: string[]) => [...new Set(xs)].sort((a, b) => a.localeCompare(b));

export function catalogueChoices(items: CatalogueItem[], wanted: CatalogueWanted): CatalogueChoices {
  const commodities = sortedUnique(items.map((i) => i.commodity));
  const commodity = commodities.includes(wanted.commodity) ? wanted.commodity : commodities[0];
  const forCommodity = items.filter((i) => i.commodity === commodity);
  const markets = sortedUnique(forCommodity.map((i) => i.market));
  const market = markets.includes(wanted.market) ? wanted.market : markets[0];
  const forMarket = forCommodity.filter((i) => i.market === market);
  const currencies = CURRENCIES.map((currency) => ({
    currency,
    available: forMarket.some((i) => i.currency === currency),
  }));
  const currency = currencies.find((c) => c.currency === wanted.currency && c.available)?.currency
    ?? currencies.find((c) => c.available)?.currency;
  const item = forMarket.find((i) => i.currency === currency);
  return {
    commodities,
    markets,
    currencies,
    selection: item && commodity && market && currency ? { commodity, market, currency, unit: item.unit } : null,
  };
}

// ---------------------------------------------------------------------------
// Freshness: a band anchored on old observations must say so (backend 45-day rule)
// ---------------------------------------------------------------------------

export interface BandFreshness {
  stale?: boolean;
  anchor_observed_on?: string | null;
  anchor_age_days?: number | null;
}


function plural(n: number, unit: string): string {
  return `${n} ${unit}${n === 1 ? "" : "s"}`;
}

function roughAge(days: number): string {
  if (days >= 365) return plural(Math.floor(days / 365.25), "year");
  if (days >= 30) return plural(Math.floor(days / 30.44), "month");
  return plural(days, "day");
}

/** null for a fresh band; otherwise a plain-language warning to show above the range. */
export function describeFreshness(band: BandFreshness): { title: string; body: string } | null {
  if (!band.stale) return null;
  const m = /^(\d{4})-(\d{2})-\d{2}$/.exec(band.anchor_observed_on ?? "");
  const days = band.anchor_age_days;
  if (!m || typeof days !== "number") {
    return {
      title: "No recorded prices behind this range",
      body: "The model has no observation to anchor this range. Check current prices before you trade.",
    };
  }
  return {
    title: `Old data: last recorded price is from ${MONTHS[Number(m[2]) - 1]} ${m[1]}`,
    body:
      `This range rests on prices about ${roughAge(days)} old (${days.toLocaleString("en-US")} days). ` +
      "Treat it as history, not today's market, and check current prices before you trade.",
  };
}
