// Types mirror docs/api-contracts.md (v1) exactly. Do not add fields here:
// the API never returns the agent's reservation price, max_qty, story or brief kind,
// and the UI must not model them.

export type Currency = "USD" | "ZiG";
export type Language = "en" | "sn" | "nd";
/** The AGENT's role. The person using the UI plays the opposite side. */
export type Role = "buyer" | "seller";
export type Status = "active" | "agreed" | "ended_no_deal";
export type ActionType = "ACCEPT" | "COUNTEROFFER" | "REJECT" | "REQUEST_CLARIFICATION";
export type EngineMode = "mock" | "live";

export interface Terms {
  /** Per-unit price, string with exactly 2 dp, e.g. "12.50". Never parse to float. */
  unit_price: string;
  currency: Currency;
  /** Whole units. */
  quantity: number;
  /** e.g. "15 kg pocket" */
  unit: string;
  /** unit_price * quantity, string with 2 dp. */
  total: string;
}

export interface ScenarioPublic {
  id: string;
  item: string;
  unit: string;
  currency: Currency;
  market_low: string;
  market_high: string;
  /** Human-readable market note. */
  market_guide: string;
}

export interface TranscriptEntry {
  message_id: string;
  speaker: "agent" | "opponent";
  text: string;
  /** Agent entries only. */
  action: ActionType | null;
  /** Agent: proposed/accepted terms. Opponent: terms the agent understood. */
  terms: Terms | null;
  /** ISO-8601 UTC. */
  at: string;
}

export interface SessionView {
  session_id: string;
  scenario: ScenarioPublic;
  agent_role: Role;
  status: Status;
  turn: number;
  transcript: TranscriptEntry[];
  current_offers: { agent: Terms | null; opponent: Terms | null };
  /** Non-null only when status === "agreed". */
  agreement: Terms | null;
  mode: EngineMode;
}

export interface HealthResponse {
  ok: boolean;
  mode: EngineMode;
}

export interface CreateSessionRequest {
  scenario_id: string;
  agent_role: Role;
  agent_opens: boolean;
  language?: Language;
}

export interface SendMessageRequest {
  /** Client-generated UUID; reuse it when retrying the same send. */
  message_id: string;
  /** 1..2000 chars. */
  text: string;
  language?: Language;
}

export type ApiErrorCode =
  | "session_not_found"
  | "scenario_not_found"
  | "session_closed"
  | "message_too_long"
  | "invalid_request"
  | "too_many_sessions"
  | "engine_unavailable"
  // Authentication (v1.1)
  | "unauthenticated"
  | "session_expired"
  | "invalid_credentials"
  | "csrf_failed"
  | "signup_disabled"
  | "email_taken"
  | "weak_password"
  | "too_many_attempts"
  // Amendment v1.2
  | "payload_too_large"
  // Amendment v1.3 / v1.5
  | "rate_limited";

export interface ApiErrorBody {
  error: ApiErrorCode | string;
  detail: string;
}

export const MAX_MESSAGE_CHARS = 2000;

// ---------------------------------------------------------------------------
// Help assistant (/api/assist). A separate helper; never part of the negotiation.
// ---------------------------------------------------------------------------

export interface AssistTurn {
  role: "user" | "assistant";
  /** 1..1000 chars. */
  text: string;
}

export interface AssistRequest {
  /** 1..500 chars (typed or voice-transcribed). */
  question: string;
  session_id?: string | null;
  /** Last <= 6 helper turns, client-held. */
  history?: AssistTurn[];
  language?: Language;
}

export interface AssistResponse {
  /** Plain text, <= 1200 chars, safe to display. */
  answer: string;
  /** 0..3 short follow-up questions. */
  suggestions: string[];
  /** Optional composer draft. The client only pre-fills; the user must press Send. */
  draft_message: string | null;
  mode: EngineMode;
}

export const MAX_ASSIST_QUESTION_CHARS = 500;
export const MAX_ASSIST_TURN_CHARS = 1000;
export const MAX_ASSIST_HISTORY = 6;

/** A deal exists only when the backend says so. Never infer it from text. */
export function isAgreed(
  view: Pick<SessionView, "status" | "agreement">,
): view is SessionView & { status: "agreed"; agreement: Terms } {
  return view.status === "agreed" && view.agreement !== null;
}

// ---------------------------------------------------------------------------
// Authentication (v1.1, docs/api-contracts.md "Authentication").
// The session cookie is HttpOnly on the API origin: the browser never reads it.
// ---------------------------------------------------------------------------

export interface User {
  id: string;
  email: string;
  display_name: string;
  /** ISO-8601. */
  created_at: string;
}

export interface AuthSessionInfo {
  /** ISO-8601: absolute expiry (8 h after sign-in). */
  expires_at: string;
  /** ISO-8601: idle expiry; every authenticated request slides it. */
  idle_expires_at: string;
}

export interface MeResponse {
  user: User;
  session: AuthSessionInfo;
}

export interface SignUpRequest {
  email: string;
  display_name: string;
  password: string;
}

export interface SignInRequest {
  email: string;
  password: string;
}

export interface DeleteAccountRequest {
  password: string;
}

/** `GET /api/auth/export` (v1.2). Kept as received; only its envelope is checked. */
export interface AccountExport {
  user: User;
  negotiations: unknown[];
  exported_at: string;
}

export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}

// ---------------------------------------------------------------------------
// ML Processing, Smart Agriculture & Smart City Intelligence (v1.5, ADR-0008).
// Strictly advisory & public-feature only: never carries reservation prices
// and never authorises or binds deals.
// ---------------------------------------------------------------------------

export interface MLModelMetrics {
  name: string;
  algorithm: string;
  task: "regression" | "classification" | "anomaly";
  train_rows: number;
  test_rows: number;
  metrics: Record<string, number>;
  feature_importances: Array<{ feature: string; importance: number }>;
}

export interface SmartCityBayPulse {
  scenario_id: string;
  item: string;
  unit: string;
  currency: Currency;
  district_origin: string;
  market_low: string;
  market_high: string;
  predicted_fair_price: string;
  lorry_arrivals: number;
  bay_occupancy_pct: number;
  spoilage_risk: "low" | "medium" | "high";
  bay_stress: "calm" | "busy" | "congested";
}

export interface NDS2Kpi {
  code: string;
  pillar: string;
  label: string;
  value: string;
  detail: string;
}

export interface MLOverviewResponse {
  dataset: {
    market_rows: number;
    negotiation_rows: number;
    commodities: number;
    districts: string[];
    currencies: Currency[];
    split: string;
    seed: number;
  };
  models: {
    price_forecaster: MLModelMetrics;
    deal_classifier: MLModelMetrics;
    anomaly_detector: MLModelMetrics;
  };
  smart_city_pulse: SmartCityBayPulse[];
  nds2_kpis: NDS2Kpi[];
  advisory_disclaimer: string;
}

export interface MLForecastRequest {
  scenario_id: string;
  season_month: number;
  lorry_arrivals: number;
  rainfall_index: number;
  fuel_index: number;
  spoilage_hours: number;
  bay_occupancy_pct: number;
  language?: Language;
}

export interface MLForecastResponse {
  scenario_id: string;
  item: string;
  unit: string;
  currency: Currency;
  predicted_unit_price: string;
  confidence_low: string;
  confidence_high: string;
  market_guide_low: string;
  market_guide_high: string;
  delta_vs_midpoint_pct: number;
  spoilage_risk: "low" | "medium" | "high";
  bay_stress: "calm" | "busy" | "congested";
  advisory_summary: string;
  top_drivers: Array<{ feature: string; impact: string }>;
}

export interface MLOfferCheckRequest {
  scenario_id: string;
  proposed_unit_price: string;
  quantity: number;
  role: "buyer" | "seller";
  turn_number?: number;
  language?: Language;
}

export interface MLOfferCheckResponse {
  scenario_id: string;
  currency: Currency;
  is_anomaly: boolean;
  anomaly_severity: "none" | "caution" | "extreme";
  anomaly_score: number;
  z_score: number;
  suspected_total_confusion: boolean;
  suggested_unit_price: string | null;
  deal_probability: number;
  posture: "strong" | "balanced" | "risky";
  advisory_message: string;
}

export interface MLDatasetSampleResponse {
  total_rows: number;
  returned_rows: number;
  columns: Array<{ name: string; description: string }>;
  rows: Array<Record<string, string | number>>;
}

// ---------------------------------------------------------------------------
// Pure in-composer draft price & quantity extractor (EN / SN / ND).
// Lives here (zero runtime imports) so both Composer and Node unit tests import it cleanly.
// ---------------------------------------------------------------------------

const WEIGHT_OR_VOLUME_RE =
  /\b\d+(?:\.\d+)?\s*(?:-|\s)?(?:kg|kgs|kilograms?|g|grams?|l|lt|ltr|litres?|liters?|ml)\b/gi;
const QTY_UNIT_RE =
  /\b(\d{1,5})\s*(?:×|x\b|units?\b|pockets?\b|bags?\b|crates?\b|bundles?\b|buckets?\b|bottles?\b|pcs\b|pieces?\b|masaga\b|mabhodhoro\b|mabhokisi\b|amasaka\b|amabhokisi\b)/i;
const QTY_PREFIX_CLAUSE_RE =
  /(?:^|[\s(])(?:for|pa|nge|zve|ze)\s+(\d{1,5})\s*(?:,|(?=\s+(?:i\s+can|we\s+can|ndinokwanisa|tinokwanisa|ngingenelisa|singenelisa|at|pa|nge|@|us\$|\$|usd|zig)\b))/i;
const QTY_TRAILING_PREP_RE = /(?:^|\s)(?:for|zve|ze)\s+(\d{1,5})\s*$/i;
const CURRENCY_BEFORE_PRICE_RE = /(?:us\$|\$|usd|zig)\s*(\d[\d,]*(?:\.\d{1,2})?)/i;
const PRICE_BEFORE_CURRENCY_RE = /\b(\d[\d,]*(?:\.\d{1,2})?)\s*(?:usd|zig)\b/i;
const PRICE_MARKER_RE = /(?:@|\bat\b|\bpa\b|\bnge\b)\s*(?:us\$|\$|usd|zig)?\s*(\d[\d,]*(?:\.\d{1,2})?)/i;
const PLAIN_NUMBER_RE = /(?:^|[^\d.-])(\d[\d,]*(?:\.\d{1,2})?)(?!\d)/;
const NON_OFFER_RE =
  /^\s*(?:hello|hi|hey|morning|good\s+morning|good\s+afternoon|thanks?|thank\s+you|i\s+accept|accept|agreed|deal|no\s+deal|walk\s+away|mhoro|mangwanani|masikati|ndinobvuma|ndabvuma|hapana\s+dhiri|sawubona|livuke\s+njani|ngiyavuma|ngivumile|alikho\s+idili)\s*[.!?]*\s*$/i;

function maskSpan(input: string, start: number, length: number): string {
  return `${input.slice(0, start)}${" ".repeat(length)}${input.slice(start + length)}`;
}

function normalizePriceToken(raw: string): string | null {
  const cleaned = raw.replace(/,/g, "").trim();
  if (!/^\d+(?:\.\d{1,2})?$/.test(cleaned)) return null;
  const [wholeRaw, frac] = cleaned.split(".");
  const whole = wholeRaw.replace(/^0+(?=\d)/, "");
  const normalized = frac !== undefined ? `${whole}.${frac}` : whole;
  // Must be strictly positive (> 0) and within reasonable Mbare Musika bounds (<= 1,000,000)
  const wholeNum = Number(whole);
  const fracNum = frac !== undefined ? Number(frac.padEnd(2, "0")) : 0;
  if (!Number.isSafeInteger(wholeNum) || wholeNum > 1_000_000) return null;
  if (wholeNum === 0 && fracNum === 0) return null;
  return normalized;
}

/**
 * Safely extract a proposed unit price and quantity from a draft negotiation message
 * across English, chiShona, and isiNdebele without false-triggering on greetings or acceptances.
 */
export function extractDraftPriceAndQty(
  text: string,
  defaultQty: number,
): { price: string; quantity: number } | null {
  const trimmed = text.trim();
  if (!trimmed || NON_OFFER_RE.test(trimmed)) return null;
  if (!/\d/.test(trimmed)) return null;

  const fallbackQty = Number.isFinite(defaultQty) && defaultQty >= 1 ? Math.min(10_000, Math.trunc(defaultQty)) : 1;

  // Ignore unit-size descriptors such as "15 kg", "50 kg", "20-litre", "2-litre".
  let working = trimmed.replace(WEIGHT_OR_VOLUME_RE, (m) => " ".repeat(m.length));
  let parsedQty: number | null = null;

  // 1. Explicit quantity with unit word ("17 pockets", "20 crates", "10 bags")
  const unitQtyMatch = QTY_UNIT_RE.exec(working);
  if (unitQtyMatch) {
    const q = Number(unitQtyMatch[1]);
    if (Number.isSafeInteger(q) && q >= 1 && q <= 10_000) {
      parsedQty = q;
      working = maskSpan(working, unitQtyMatch.index, unitQtyMatch[0].length);
    }
  }

  // 2. Prefix quantity clause ("For 17, I can do ...", "Pa 17, 150", "Nge 17, US$150")
  if (parsedQty === null) {
    const prefixQtyMatch = QTY_PREFIX_CLAUSE_RE.exec(working);
    if (prefixQtyMatch) {
      const q = Number(prefixQtyMatch[1]);
      if (Number.isSafeInteger(q) && q >= 1 && q <= 10_000) {
        parsedQty = q;
        working = maskSpan(working, prefixQtyMatch.index, prefixQtyMatch[0].length);
      }
    }
  }

  // 3. Extract price (prefer explicit currency-marked, then price-marker, then remaining number)
  let priceToken: string | null = null;
  const currencyBefore = CURRENCY_BEFORE_PRICE_RE.exec(working);
  if (currencyBefore) {
    priceToken = currencyBefore[1];
    working = maskSpan(working, currencyBefore.index, currencyBefore[0].length);
  } else {
    const currencyAfter = PRICE_BEFORE_CURRENCY_RE.exec(working);
    if (currencyAfter) {
      priceToken = currencyAfter[1];
      working = maskSpan(working, currencyAfter.index, currencyAfter[0].length);
    } else {
      const marked = PRICE_MARKER_RE.exec(working);
      if (marked) {
        priceToken = marked[1];
        working = maskSpan(working, marked.index, marked[0].length);
      }
    }
  }

  // If price came first ("US$150 for 17"), check for trailing quantity phrase
  if (parsedQty === null && priceToken !== null) {
    const trailingQty = QTY_TRAILING_PREP_RE.exec(working);
    if (trailingQty) {
      const q = Number(trailingQty[1]);
      if (Number.isSafeInteger(q) && q >= 1 && q <= 10_000) {
        parsedQty = q;
        working = maskSpan(working, trailingQty.index, trailingQty[0].length);
      }
    }
  }

  if (priceToken === null) {
    const plain = PLAIN_NUMBER_RE.exec(working);
    if (plain) {
      priceToken = plain[1];
    }
  }

  if (!priceToken) return null;
  const normalizedPrice = normalizePriceToken(priceToken);
  if (!normalizedPrice) return null;

  return {
    price: normalizedPrice,
    quantity: parsedQty ?? fallbackQty,
  };
}

/**
 * Cleanly replace the matched draft price token with a safe per-unit price,
 * preserving surrounding wording, quantity, and currency labels.
 */
export function replaceDraftPriceWithUnitPrice(
  draft: string,
  matchedPrice: string,
  suggestedUnitPrice: string,
): string {
  const escaped = matchedPrice.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  // Match either exact token or comma-grouped variant (e.g. "1,500" for "1500")
  const withCommas = matchedPrice.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const escapedCommas = withCommas.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const pattern = new RegExp(`(?<!\\d)(?:${escapedCommas}|${escaped})(?!\\d)`);
  if (pattern.test(draft)) {
    return draft.replace(pattern, suggestedUnitPrice);
  }
  return suggestedUnitPrice;
}
