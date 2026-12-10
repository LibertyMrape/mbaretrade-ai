// Typed client for the market, logistics and SMS-simulator endpoints (MX capstone extension).
//
//   GET  /api/market/commodities                           -> {basis: observed, provenance, items}
//   GET  /api/market/prices?commodity&market&currency      -> {..series, basis: observed, observations}
//   GET  /api/market/forecast?commodity&market&currency&on -> FairPriceBand (+ anchor, stale, disclaimer)
//   POST /api/logistics/recommend {commodity, day, market?, currency?} -> ArrivalPlan, basis "modelled"
//   POST /api/sms/simulate {text}                          -> {reply, chars, simulated: true}
//
// Shapes follow backend/app/api/market_routes.py and docs/api-contracts.md; tests/market.test.mjs
// pins them.
//
// The HTTP transport (cookies, CSRF header, 401 -> sign-in, error shape) is injected; production
// wiring lives in lib/market-api.ts and reuses lib/api.ts. Keeping this module free of runtime
// imports lets `node --test` load it directly.
//
// Rules: copy ONLY contract fields; money stays a <=2dp decimal string; a response in another
// currency than the one asked for is rejected, never converted; nothing here asks for or shows a
// reservation price or limit.

import type { ArrivalSlot, CatalogueItem, FairPriceBand, MarketCurrency } from "./market-view";

export interface MarketTransport {
  get(path: string): Promise<unknown>;
  post(path: string, body: unknown): Promise<unknown>;
}

/** Raised when a response does not match the contract. Same shape as ApiError (status/code/detail). */
export class MarketClientError extends Error {
  readonly status = 0;
  readonly code = "bad_response";
  readonly detail: string;
  constructor(what: string) {
    const detail = `Unexpected response from server (${what}).`;
    super(`0 bad_response: ${detail}`);
    this.name = "MarketClientError";
    this.detail = detail;
  }
}

export const MARKET_CURRENCIES: readonly MarketCurrency[] = ["USD", "ZiG"];

type Obj = Record<string, unknown>;

function bad(what: string): never {
  throw new MarketClientError(what);
}
function obj(v: unknown, what: string): Obj {
  if (typeof v !== "object" || v === null || Array.isArray(v)) bad(what);
  return v as Obj;
}
function str(v: unknown, what: string): string {
  if (typeof v !== "string" || v.trim() === "") bad(what);
  return v;
}
const MONEY_RE = /^\d+(\.\d{1,2})?$/;
function money(v: unknown, what: string): string {
  if (typeof v !== "string" || !MONEY_RE.test(v)) bad(what);
  return v;
}
/** Integer cents, for ordering checks only. */
function cents(m: string): number {
  const [whole, frac = ""] = m.split(".");
  return Number(whole) * 100 + Number(frac.padEnd(2, "0"));
}
function isoDate(v: unknown, what: string): string {
  if (typeof v !== "string" || !/^\d{4}-\d{2}-\d{2}/.test(v)) bad(what);
  return v.slice(0, 10);
}
function currency(v: unknown, expected: MarketCurrency | undefined, what: string): MarketCurrency {
  if (typeof v !== "string" || !(MARKET_CURRENCIES as readonly string[]).includes(v)) bad(what);
  if (expected && v !== expected) bad(`${what}: asked for ${expected}, got ${v}`);
  return v as MarketCurrency;
}

function query(params: Record<string, string | undefined>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v) q.set(k, v);
  const s = q.toString();
  return s ? `?${s}` : "";
}

// ---------------------------------------------------------------------------
// Fair-price band
// ---------------------------------------------------------------------------

type BandCore = Omit<FairPriceBand, "anchor_observed_on" | "anchor_age_days" | "stale" | "disclaimer">;

function parseBandCore(v: unknown, expectedCurrency: MarketCurrency | undefined, what: string): BandCore {
  const o = obj(v, what);
  const low = money(o.low, `${what}.low`);
  const mid = money(o.mid, `${what}.mid`);
  const high = money(o.high, `${what}.high`);
  if (!(cents(low) <= cents(mid) && cents(mid) <= cents(high))) bad(`${what} band order`);
  if (cents(low) <= 0) bad(`${what}.low`);
  const coverage = str(o.coverage, `${what}.coverage`);
  if (!/^0?\.\d+$/.test(coverage) || Number(coverage) <= 0) bad(`${what}.coverage`);
  if (o.basis !== "modelled") bad(`${what}.basis`);
  return {
    commodity: str(o.commodity, `${what}.commodity`),
    market: str(o.market, `${what}.market`),
    unit: str(o.unit, `${what}.unit`),
    currency: currency(o.currency, expectedCurrency, `${what}.currency`),
    on: isoDate(o.on, `${what}.on`),
    low,
    mid,
    high,
    coverage,
    model_version: str(o.model_version, `${what}.model_version`),
    provenance: str(o.provenance, `${what}.provenance`),
    basis: "modelled",
  };
}

function nullableDate(v: unknown, what: string): string | null {
  return v === null ? null : isoDate(v, what);
}

export function parseBand(v: unknown, expectedCurrency?: MarketCurrency): FairPriceBand {
  const core = parseBandCore(v, expectedCurrency, "forecast");
  const o = v as Obj;
  if (typeof o.stale !== "boolean") bad("forecast.stale");
  const age = o.anchor_age_days;
  if (age !== null && (typeof age !== "number" || !Number.isInteger(age) || age < 0)) bad("forecast.anchor_age_days");
  return {
    ...core,
    anchor_observed_on: nullableDate(o.anchor_observed_on, "forecast.anchor_observed_on"),
    anchor_age_days: age as number | null,
    stale: o.stale,
    disclaimer: str(o.disclaimer, "forecast.disclaimer"),
  };
}

// ---------------------------------------------------------------------------
// Catalogue and price history (observed data)
// ---------------------------------------------------------------------------

export interface Catalogue {
  basis: "observed";
  provenance: string;
  /** One entry per series: a commodity at a market in one currency. */
  items: CatalogueItem[];
}

export function parseCatalogue(v: unknown): Catalogue {
  const o = obj(v, "commodities");
  if (o.basis !== "observed") bad("commodities.basis");
  const provenance = str(o.provenance, "commodities.provenance");
  if (!Array.isArray(o.items)) bad("commodities.items");
  const items = o.items.map((raw, i): CatalogueItem => {
    const it = obj(raw, `commodities.items[${i}]`);
    return {
      commodity: str(it.commodity, `commodities.items[${i}].commodity`),
      market: str(it.market, `commodities.items[${i}].market`),
      unit: str(it.unit, `commodities.items[${i}].unit`),
      currency: currency(it.currency, undefined, `commodities.items[${i}].currency`),
    };
  });
  return { basis: "observed", provenance, items };
}

export interface PricePoint {
  /** ISO date, YYYY-MM-DD. */
  observed_on: string;
  /** Per unit, <=2dp decimal string, exactly as the server sent it. */
  price: string;
}

export interface PriceHistory {
  commodity: string;
  market: string;
  unit: string;
  currency: MarketCurrency;
  basis: "observed";
  provenance: string;
  /** Oldest first. */
  observations: PricePoint[];
}

export function parsePriceHistory(v: unknown, expectedCurrency?: MarketCurrency): PriceHistory {
  const o = obj(v, "prices");
  if (o.basis !== "observed") bad("prices.basis");
  if (!Array.isArray(o.observations)) bad("prices.observations");
  const observations = o.observations.map((r, i) => {
    const p = obj(r, `prices.observations[${i}]`);
    return {
      observed_on: isoDate(p.observed_on, `prices.observations[${i}].observed_on`),
      price: money(p.price, `prices.observations[${i}].price`),
    };
  });
  observations.sort((a, b) => (a.observed_on < b.observed_on ? -1 : a.observed_on > b.observed_on ? 1 : 0));
  return {
    commodity: str(o.commodity, "prices.commodity"),
    market: str(o.market, "prices.market"),
    unit: str(o.unit, "prices.unit"),
    currency: currency(o.currency, expectedCurrency, "prices.currency"),
    basis: "observed",
    provenance: str(o.provenance, "prices.provenance"),
    observations,
  };
}

// ---------------------------------------------------------------------------
// Logistics (modelled arrival slots)
// ---------------------------------------------------------------------------

export type PlanPriceBand = BandCore & { anchor_observed_on: string | null; note: string };

export interface ArrivalPlan {
  basis: "modelled";
  profile_version: string;
  assumptions: string[];
  /** ISO date the plan is for. */
  day: string;
  weekday: string;
  perishability: string;
  /** Best first. */
  slots: ArrivalSlot[];
  price_band: PlanPriceBand | null;
  disclaimer: string;
}

function hhmm(v: unknown, what: string): string {
  if (typeof v !== "string" || !/^([01]\d|2[0-3]):[0-5]\d$/.test(v)) bad(what);
  return v;
}

function unitInterval(v: unknown, what: string): string {
  if (typeof v !== "string" || !/^(0(\.\d{1,2})?|1(\.0{1,2})?)$/.test(v)) bad(what);
  return v;
}

function stringList(v: unknown, what: string): string[] {
  if (!Array.isArray(v) || v.some((x) => typeof x !== "string")) bad(what);
  return [...(v as string[])];
}

export interface ArrivalRequest {
  commodity: string;
  day: string;
  /** Omitted -> the server default (Mbare). */
  market?: string;
  /** Set to attach a fair-price band in that currency (never converted). */
  currency?: MarketCurrency;
}

export function parseArrivalPlan(v: unknown): ArrivalPlan {
  const o = obj(v, "logistics");
  if (o.basis !== "modelled") bad("logistics.basis");
  if (!Array.isArray(o.slots)) bad("logistics.slots");
  const slots = o.slots.map((raw, i): ArrivalSlot => {
    const s = obj(raw, `logistics.slots[${i}]`);
    // Every slot must say it is modelled. Nothing is ever shown as measured.
    if (s.basis !== "modelled") bad(`logistics.slots[${i}].basis`);
    return {
      start: hhmm(s.start, `logistics.slots[${i}].start`),
      end: hhmm(s.end, `logistics.slots[${i}].end`),
      congestion_index: unitInterval(s.congestion_index, `logistics.slots[${i}].congestion_index`),
      score: money(s.score, `logistics.slots[${i}].score`),
      perishability: str(s.perishability, `logistics.slots[${i}].perishability`),
      reasons: stringList(s.reasons, `logistics.slots[${i}].reasons`),
      basis: "modelled",
    };
  });
  let price_band: PlanPriceBand | null = null;
  if (o.price_band !== null && o.price_band !== undefined) {
    const pb = o.price_band as Obj;
    price_band = {
      ...parseBandCore(pb, undefined, "logistics.price_band"),
      anchor_observed_on: nullableDate(pb.anchor_observed_on ?? null, "logistics.price_band.anchor_observed_on"),
      note: str(pb.note, "logistics.price_band.note"),
    };
  }
  return {
    basis: "modelled",
    profile_version: str(o.profile_version, "logistics.profile_version"),
    assumptions: stringList(o.assumptions, "logistics.assumptions"),
    day: isoDate(o.day, "logistics.day"),
    weekday: str(o.weekday, "logistics.weekday"),
    perishability: str(o.perishability, "logistics.perishability"),
    slots,
    price_band,
    disclaimer: str(o.disclaimer, "logistics.disclaimer"),
  };
}

// ---------------------------------------------------------------------------
// SMS / USSD simulator
// ---------------------------------------------------------------------------

export interface SmsReply {
  reply: string;
  chars: number;
}

/** `{reply, chars, simulated: true}`; anything else (including `simulated: false`) is rejected. */
export function parseSmsReply(v: unknown): SmsReply {
  const o = obj(v, "sms");
  if (typeof o.reply !== "string") bad("sms.reply");
  if (typeof o.chars !== "number" || !Number.isInteger(o.chars) || o.chars < 0) bad("sms.chars");
  if (o.simulated !== true) bad("sms.simulated");
  return { reply: o.reply, chars: o.chars };
}

// ---------------------------------------------------------------------------
// Errors -> plain sentences
// ---------------------------------------------------------------------------

const UNREACHABLE = "Could not reach the server. Check your connection and try again.";

/**
 * A safe, plain sentence for any error from this client or its transport. Server `detail` is shown
 * only for 4xx answers (the contract says it is safe to display); 5xx detail is never shown.
 * `context.currency` turns "no series" into advice that never suggests converting currencies.
 */
export function marketErrorMessage(err: unknown, context?: { currency?: MarketCurrency }): string {
  if (typeof err !== "object" || err === null) return "Something went wrong. Try again.";
  const e = err as { status?: unknown; code?: unknown; detail?: unknown };
  const status = typeof e.status === "number" ? e.status : null;
  const code = typeof e.code === "string" ? e.code : null;
  const detail = typeof e.detail === "string" ? e.detail.trim() : "";
  if (status === null || code === null) return "Something went wrong. Try again.";
  if (code === "network_error" || code === "timeout") return UNREACHABLE;
  if (code === "bad_response") return "The server sent data we could not read safely, so nothing is shown.";
  if (status === 401) return "Your session has ended. Sign in again to continue.";
  if (status === 429) return "Too many requests. Wait a moment and try again.";
  if (status === 503) return "Market data is temporarily unavailable. Try again shortly.";
  if (status >= 500) return "Something went wrong on the server. Try again shortly.";
  if (code === "series_not_found" && context?.currency === "ZiG") {
    return "No ZiG prices are recorded for this commodity and market. Prices are never converted from US$; choose US$ to see the recorded series.";
  }
  if (code === "series_not_found" && context?.currency === "USD") {
    return "No US$ prices are recorded for this commodity and market. Try another market.";
  }
  if (code === "forecast_unavailable" && context) return "The model has no range for that date. Try a different date.";
  if (status >= 400) return detail || "That request was not accepted. Check your choices and try again.";
  return "Something went wrong. Try again.";
}

// ---------------------------------------------------------------------------
// Client
// ---------------------------------------------------------------------------

export interface MarketQuery {
  commodity: string;
  /** Omitted -> the server's default market. */
  market?: string;
  currency: MarketCurrency;
}

export interface MarketClient {
  commodities(): Promise<Catalogue>;
  prices(q: MarketQuery): Promise<PriceHistory>;
  forecast(q: MarketQuery & { on: string }): Promise<FairPriceBand>;
  recommendArrival(req: ArrivalRequest): Promise<ArrivalPlan>;
  simulateSms(text: string): Promise<SmsReply>;
}

export function createMarketClient(t: MarketTransport): MarketClient {
  return {
    async commodities() {
      return parseCatalogue(await t.get("/api/market/commodities"));
    },
    async prices(q) {
      const path = `/api/market/prices${query({ commodity: q.commodity, market: q.market, currency: q.currency })}`;
      return parsePriceHistory(await t.get(path), q.currency);
    },
    async forecast(q) {
      const path = `/api/market/forecast${query({ commodity: q.commodity, market: q.market, currency: q.currency, on: q.on })}`;
      return parseBand(await t.get(path), q.currency);
    },
    async recommendArrival(req) {
      const body: ArrivalRequest = { commodity: req.commodity, day: req.day };
      if (req.market) body.market = req.market;
      if (req.currency) body.currency = req.currency;
      return parseArrivalPlan(await t.post("/api/logistics/recommend", body));
    },
    async simulateSms(text) {
      return parseSmsReply(await t.post("/api/sms/simulate", { text }));
    },
  };
}
