// Typed client for the v1 + v1.1 (auth) API (docs/api-contracts.md).
//
// Transport (fixed at build time):
//   - NEXT_PUBLIC_USE_MOCK=1 -> in-browser mock, with mock auth and a "Demo mode – not secure" badge
//   - otherwise              -> the real backend at NEXT_PUBLIC_API_BASE
// There is NO automatic offline fallback (ADR-0007): when the backend is unreachable the UI
// says so ("Service unavailable") and never appears to work while unauthenticated.
//
// Every request is sent with `credentials: "include"` (the session cookie is HttpOnly on the
// API origin, so the browser never reads it) and every non-GET request carries `X-MBT-CSRF: 1`.

import { parseRetryAfter } from "./auth/retry-after";
import { ApiError } from "./errors";
import {
  mockApi,
  mockAuthApi,
  mockMlApi,
  requireMockSession,
  type AuthApi,
  type MLApi,
  type NegotiationApi,
} from "./mock-api";
import {
  MAX_ASSIST_HISTORY,
  MAX_ASSIST_QUESTION_CHARS,
  MAX_ASSIST_TURN_CHARS,
  type ActionType,
  type AssistRequest,
  type AssistResponse,
  type CreateSessionRequest,
  type Currency,
  type EngineMode,
  type AccountExport,
  type ChangePasswordRequest,
  type DeleteAccountRequest,
  type HealthResponse,
  type Language,
  type MeResponse,
  type MLDatasetSampleResponse,
  type MLForecastRequest,
  type MLForecastResponse,
  type MLModelMetrics,
  type MLOfferCheckRequest,
  type MLOfferCheckResponse,
  type MLOverviewResponse,
  type NDS2Kpi,
  type Role,
  type SignInRequest,
  type SignUpRequest,
  type SmartCityBayPulse,
  type User,
  type ScenarioPublic,
  type SendMessageRequest,
  type SessionView,
  type Status,
  type Terms,
  type TranscriptEntry,
} from "./types";

// "/" means same origin: the Next.js server proxies /api/* to BACKEND_URL (next.config.ts), which
// keeps the SameSite=Strict session cookie first-party on hosts such as *.vercel.app.
export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000").replace(/\/+$/, "");
/** True only when NEXT_PUBLIC_USE_MOCK=1. Mock auth is not security; the UI must say so. */
export const DEMO_MODE = process.env.NEXT_PUBLIC_USE_MOCK === "1";
/** Show the one-click "Try the demo" guest sign-in (needs DEMO_MODE=true on the backend). */
export const DEMO_LOGIN = DEMO_MODE || process.env.NEXT_PUBLIC_DEMO_LOGIN === "1";

const HEALTH_TIMEOUT_MS = 3_000;
const AUTH_TIMEOUT_MS = 15_000;
const REQUEST_TIMEOUT_MS = 45_000;
export const CSRF_HEADER = "X-MBT-CSRF";

export type Transport = { kind: "backend" } | { kind: "mock" };

// ---------------------------------------------------------------------------
// Response sanitisers: copy ONLY contract fields, so any unexpected extra field
// from the server is never held in UI state.
// ---------------------------------------------------------------------------

const CURRENCIES: readonly Currency[] = ["USD", "ZiG"];
const ROLES: readonly Role[] = ["buyer", "seller"];
const STATUSES: readonly Status[] = ["active", "agreed", "ended_no_deal"];
const ACTIONS: readonly ActionType[] = ["ACCEPT", "COUNTEROFFER", "REJECT", "REQUEST_CLARIFICATION"];
const MODES: readonly EngineMode[] = ["mock", "live"];

type Obj = Record<string, unknown>;

function bad(what: string): never {
  throw new ApiError(0, "bad_response", `Unexpected response from server (${what}).`);
}
function obj(v: unknown, what: string): Obj {
  if (typeof v !== "object" || v === null || Array.isArray(v)) bad(what);
  return v as Obj;
}
function str(v: unknown, what: string): string {
  if (typeof v !== "string") bad(what);
  return v;
}
function moneyStr(v: unknown, what: string): string {
  const s = str(v, what);
  if (!/^-?\d+(\.\d{1,2})?$/.test(s)) bad(what);
  return s;
}
function oneOf<T extends string>(v: unknown, allowed: readonly T[], what: string): T {
  if (typeof v !== "string" || !(allowed as readonly string[]).includes(v)) bad(what);
  return v as T;
}
function int(v: unknown, what: string): number {
  if (typeof v !== "number" || !Number.isSafeInteger(v)) bad(what);
  return v;
}
function num(v: unknown, what: string): number {
  if (typeof v !== "number" || !Number.isFinite(v)) bad(what);
  return v;
}
function bool(v: unknown, what: string): boolean {
  if (typeof v !== "boolean") bad(what);
  return v;
}

const SPOILAGE_RISKS = ["low", "medium", "high"] as const;
const BAY_STRESSES = ["calm", "busy", "congested"] as const;
const ML_TASKS = ["regression", "classification", "anomaly"] as const;
const ANOMALY_SEVERITIES = ["none", "caution", "extreme"] as const;
const POSTURES = ["strong", "balanced", "risky"] as const;

function pickMLModelMetrics(v: unknown, what: string): MLModelMetrics {
  const o = obj(v, what);
  const rawMetrics = obj(o.metrics, `${what}.metrics`);
  const metrics: Record<string, number> = {};
  for (const [k, val] of Object.entries(rawMetrics)) {
    metrics[k] = num(val, `${what}.metrics.${k}`);
  }
  if (!Array.isArray(o.feature_importances)) bad(`${what}.feature_importances`);
  const feature_importances = o.feature_importances.map((entry, i) => {
    const f = obj(entry, `${what}.feature_importances[${i}]`);
    return {
      feature: str(f.feature, `${what}.feature_importances[${i}].feature`),
      importance: num(f.importance, `${what}.feature_importances[${i}].importance`),
    };
  });
  return {
    name: str(o.name, `${what}.name`),
    algorithm: str(o.algorithm, `${what}.algorithm`),
    task: oneOf(o.task, ML_TASKS, `${what}.task`),
    train_rows: int(o.train_rows, `${what}.train_rows`),
    test_rows: int(o.test_rows, `${what}.test_rows`),
    metrics,
    feature_importances,
  };
}

function pickSmartCityBayPulse(v: unknown, i: number): SmartCityBayPulse {
  const o = obj(v, `smart_city_pulse[${i}]`);
  return {
    scenario_id: str(o.scenario_id, `smart_city_pulse[${i}].scenario_id`),
    item: str(o.item, `smart_city_pulse[${i}].item`),
    unit: str(o.unit, `smart_city_pulse[${i}].unit`),
    currency: oneOf(o.currency, CURRENCIES, `smart_city_pulse[${i}].currency`),
    district_origin: str(o.district_origin, `smart_city_pulse[${i}].district_origin`),
    market_low: moneyStr(o.market_low, `smart_city_pulse[${i}].market_low`),
    market_high: moneyStr(o.market_high, `smart_city_pulse[${i}].market_high`),
    predicted_fair_price: moneyStr(o.predicted_fair_price, `smart_city_pulse[${i}].predicted_fair_price`),
    lorry_arrivals: int(o.lorry_arrivals, `smart_city_pulse[${i}].lorry_arrivals`),
    bay_occupancy_pct: num(o.bay_occupancy_pct, `smart_city_pulse[${i}].bay_occupancy_pct`),
    spoilage_risk: oneOf(o.spoilage_risk, SPOILAGE_RISKS, `smart_city_pulse[${i}].spoilage_risk`),
    bay_stress: oneOf(o.bay_stress, BAY_STRESSES, `smart_city_pulse[${i}].bay_stress`),
  };
}

function pickNDS2Kpi(v: unknown, i: number): NDS2Kpi {
  const o = obj(v, `nds2_kpis[${i}]`);
  return {
    code: str(o.code, `nds2_kpis[${i}].code`),
    pillar: str(o.pillar, `nds2_kpis[${i}].pillar`),
    label: str(o.label, `nds2_kpis[${i}].label`),
    value: str(o.value, `nds2_kpis[${i}].value`),
    detail: str(o.detail, `nds2_kpis[${i}].detail`),
  };
}

function pickMLOverview(v: unknown): MLOverviewResponse {
  const o = obj(v, "ml overview");
  const ds = obj(o.dataset, "ml.dataset");
  const models = obj(o.models, "ml.models");
  if (!Array.isArray(ds.districts)) bad("ml.dataset.districts");
  if (!Array.isArray(ds.currencies)) bad("ml.dataset.currencies");
  if (!Array.isArray(o.smart_city_pulse)) bad("ml.smart_city_pulse");
  if (!Array.isArray(o.nds2_kpis)) bad("ml.nds2_kpis");
  return {
    dataset: {
      market_rows: int(ds.market_rows, "ml.dataset.market_rows"),
      negotiation_rows: int(ds.negotiation_rows, "ml.dataset.negotiation_rows"),
      commodities: int(ds.commodities, "ml.dataset.commodities"),
      districts: ds.districts.map((d, i) => str(d, `ml.dataset.districts[${i}]`)),
      currencies: ds.currencies.map((c, i) => oneOf(c, CURRENCIES, `ml.dataset.currencies[${i}]`)),
      split: str(ds.split, "ml.dataset.split"),
      seed: int(ds.seed, "ml.dataset.seed"),
    },
    models: {
      price_forecaster: pickMLModelMetrics(models.price_forecaster, "ml.models.price_forecaster"),
      deal_classifier: pickMLModelMetrics(models.deal_classifier, "ml.models.deal_classifier"),
      anomaly_detector: pickMLModelMetrics(models.anomaly_detector, "ml.models.anomaly_detector"),
    },
    smart_city_pulse: o.smart_city_pulse.map(pickSmartCityBayPulse),
    nds2_kpis: o.nds2_kpis.map(pickNDS2Kpi),
    advisory_disclaimer: str(o.advisory_disclaimer, "ml.advisory_disclaimer"),
  };
}

function pickMLForecast(v: unknown): MLForecastResponse {
  const o = obj(v, "ml forecast");
  if (!Array.isArray(o.top_drivers)) bad("ml.forecast.top_drivers");
  return {
    scenario_id: str(o.scenario_id, "ml.forecast.scenario_id"),
    item: str(o.item, "ml.forecast.item"),
    unit: str(o.unit, "ml.forecast.unit"),
    currency: oneOf(o.currency, CURRENCIES, "ml.forecast.currency"),
    predicted_unit_price: moneyStr(o.predicted_unit_price, "ml.forecast.predicted_unit_price"),
    confidence_low: moneyStr(o.confidence_low, "ml.forecast.confidence_low"),
    confidence_high: moneyStr(o.confidence_high, "ml.forecast.confidence_high"),
    market_guide_low: moneyStr(o.market_guide_low, "ml.forecast.market_guide_low"),
    market_guide_high: moneyStr(o.market_guide_high, "ml.forecast.market_guide_high"),
    delta_vs_midpoint_pct: num(o.delta_vs_midpoint_pct, "ml.forecast.delta_vs_midpoint_pct"),
    spoilage_risk: oneOf(o.spoilage_risk, SPOILAGE_RISKS, "ml.forecast.spoilage_risk"),
    bay_stress: oneOf(o.bay_stress, BAY_STRESSES, "ml.forecast.bay_stress"),
    advisory_summary: str(o.advisory_summary, "ml.forecast.advisory_summary"),
    top_drivers: o.top_drivers.map((d, i) => {
      const f = obj(d, `ml.forecast.top_drivers[${i}]`);
      return {
        feature: str(f.feature, `ml.forecast.top_drivers[${i}].feature`),
        impact: str(f.impact, `ml.forecast.top_drivers[${i}].impact`),
      };
    }),
  };
}

function pickMLOfferCheck(v: unknown): MLOfferCheckResponse {
  const o = obj(v, "ml offer check");
  return {
    scenario_id: str(o.scenario_id, "ml.check.scenario_id"),
    currency: oneOf(o.currency, CURRENCIES, "ml.check.currency"),
    is_anomaly: bool(o.is_anomaly, "ml.check.is_anomaly"),
    anomaly_severity: oneOf(o.anomaly_severity, ANOMALY_SEVERITIES, "ml.check.anomaly_severity"),
    anomaly_score: num(o.anomaly_score, "ml.check.anomaly_score"),
    z_score: num(o.z_score, "ml.check.z_score"),
    suspected_total_confusion: bool(o.suspected_total_confusion, "ml.check.suspected_total_confusion"),
    suggested_unit_price:
      o.suggested_unit_price === null || o.suggested_unit_price === undefined
        ? null
        : moneyStr(o.suggested_unit_price, "ml.check.suggested_unit_price"),
    deal_probability: num(o.deal_probability, "ml.check.deal_probability"),
    posture: oneOf(o.posture, POSTURES, "ml.check.posture"),
    advisory_message: str(o.advisory_message, "ml.check.advisory_message"),
  };
}

function pickMLDatasetSample(v: unknown): MLDatasetSampleResponse {
  const o = obj(v, "ml dataset sample");
  if (!Array.isArray(o.columns)) bad("ml.dataset.columns");
  if (!Array.isArray(o.rows)) bad("ml.dataset.rows");
  const columns = o.columns.map((c, i) => {
    const col = obj(c, `ml.dataset.columns[${i}]`);
    return {
      name: str(col.name, `ml.dataset.columns[${i}].name`),
      description: str(col.description, `ml.dataset.columns[${i}].description`),
    };
  });
  const rows = o.rows.map((r, i) => {
    const rowObj = obj(r, `ml.dataset.rows[${i}]`);
    const clean: Record<string, string | number> = {};
    for (const [k, val] of Object.entries(rowObj)) {
      if (typeof val === "string" || (typeof val === "number" && Number.isFinite(val))) {
        clean[k] = val;
      }
    }
    return clean;
  });
  return {
    total_rows: int(o.total_rows, "ml.dataset.total_rows"),
    returned_rows: int(o.returned_rows, "ml.dataset.returned_rows"),
    columns,
    rows,
  };
}

function pickTerms(v: unknown): Terms | null {
  if (v === null || v === undefined) return null;
  const o = obj(v, "terms");
  return {
    unit_price: moneyStr(o.unit_price, "terms.unit_price"),
    currency: oneOf(o.currency, CURRENCIES, "terms.currency"),
    quantity: int(o.quantity, "terms.quantity"),
    unit: str(o.unit, "terms.unit"),
    total: moneyStr(o.total, "terms.total"),
  };
}

function pickScenario(v: unknown): ScenarioPublic {
  const o = obj(v, "scenario");
  return {
    id: str(o.id, "scenario.id"),
    item: str(o.item, "scenario.item"),
    unit: str(o.unit, "scenario.unit"),
    currency: oneOf(o.currency, CURRENCIES, "scenario.currency"),
    market_low: moneyStr(o.market_low, "scenario.market_low"),
    market_high: moneyStr(o.market_high, "scenario.market_high"),
    market_guide: str(o.market_guide, "scenario.market_guide"),
  };
}

function pickEntry(v: unknown): TranscriptEntry {
  const o = obj(v, "transcript entry");
  return {
    message_id: str(o.message_id, "entry.message_id"),
    speaker: oneOf(o.speaker, ["agent", "opponent"] as const, "entry.speaker"),
    text: str(o.text, "entry.text"),
    action: o.action === null || o.action === undefined ? null : oneOf(o.action, ACTIONS, "entry.action"),
    terms: pickTerms(o.terms),
    at: str(o.at, "entry.at"),
  };
}

export function pickSessionView(v: unknown): SessionView {
  const o = obj(v, "session");
  const offers = obj(o.current_offers, "current_offers");
  const transcript = o.transcript;
  if (!Array.isArray(transcript)) bad("transcript");
  const status = oneOf(o.status, STATUSES, "status");
  const agreement = pickTerms(o.agreement);
  return {
    session_id: str(o.session_id, "session_id"),
    scenario: pickScenario(o.scenario),
    agent_role: oneOf(o.agent_role, ROLES, "agent_role"),
    status,
    turn: int(o.turn, "turn"),
    transcript: transcript.map(pickEntry),
    current_offers: { agent: pickTerms(offers.agent), opponent: pickTerms(offers.opponent) },
    // Contract: agreement is non-null only when status === "agreed". Enforce it client-side too.
    agreement: status === "agreed" ? agreement : null,
    mode: oneOf(o.mode, MODES, "mode"),
  };
}

function pickAssist(v: unknown): AssistResponse {
  const o = obj(v, "assist");
  const suggestions = Array.isArray(o.suggestions) ? o.suggestions : [];
  return {
    answer: str(o.answer, "assist.answer").slice(0, 1200),
    suggestions: suggestions
      .filter((x): x is string => typeof x === "string" && x.trim().length > 0)
      .slice(0, 3),
    draft_message: o.draft_message === null || o.draft_message === undefined ? null : str(o.draft_message, "assist.draft_message"),
    mode: oneOf(o.mode, MODES, "assist.mode"),
  };
}

function isoStr(v: unknown, what: string): string {
  const s = str(v, what);
  if (Number.isNaN(Date.parse(s))) bad(what);
  return s;
}

export function pickUser(v: unknown): User {
  const o = obj(v, "user");
  return {
    id: str(o.id, "user.id"),
    email: str(o.email, "user.email"),
    display_name: str(o.display_name, "user.display_name"),
    created_at: isoStr(o.created_at, "user.created_at"),
  };
}

/** `{ user }` from signup/signin. */
function pickUserEnvelope(v: unknown): User {
  return pickUser(obj(v, "auth response").user);
}

function pickExport(v: unknown): AccountExport {
  const o = obj(v, "export");
  if (!Array.isArray(o.negotiations)) bad("export.negotiations");
  return { user: pickUser(o.user), negotiations: o.negotiations, exported_at: str(o.exported_at, "export.exported_at") };
}

export function pickMe(v: unknown): MeResponse {
  const o = obj(v, "me");
  const session = obj(o.session, "me.session");
  return {
    user: pickUser(o.user),
    session: {
      expires_at: isoStr(session.expires_at, "session.expires_at"),
      idle_expires_at: isoStr(session.idle_expires_at, "session.idle_expires_at"),
    },
  };
}

/** Build a contract-shaped assist body: trimmed question, last <= 6 turns, each clipped to the limit. */
function assistBody(req: AssistRequest): AssistRequest {
  const body: AssistRequest = {
    question: req.question.trim().slice(0, MAX_ASSIST_QUESTION_CHARS),
    session_id: req.session_id ?? null,
    history: (req.history ?? [])
      .filter((t) => t.text.trim().length > 0)
      .slice(-MAX_ASSIST_HISTORY)
      .map((t) => ({ role: t.role, text: t.text.slice(0, MAX_ASSIST_TURN_CHARS) })),
  };
  if (req.language) body.language = req.language;
  return body;
}

// ---------------------------------------------------------------------------
// HTTP transport
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Session hooks: the auth layer registers these; this module stays React-free.
// ---------------------------------------------------------------------------

type SessionLostHandler = (err: ApiError) => void;
let sessionLostHandler: SessionLostHandler | null = null;
const activityListeners = new Set<() => void>();

/**
 * Called on any 401 that means "the signed-in session is gone" (not `invalid_credentials`),
 * except on requests that opt out. The auth gate uses it to go to /signin?next=...
 * Returns an unregister function.
 */
export function setSessionLostHandler(handler: SessionLostHandler | null): () => void {
  sessionLostHandler = handler;
  return () => {
    if (sessionLostHandler === handler) sessionLostHandler = null;
  };
}

/** Notified after every successful authenticated request (the server slid the idle timeout). */
export function onAuthenticatedActivity(listener: () => void): () => void {
  activityListeners.add(listener);
  return () => {
    activityListeners.delete(listener);
  };
}

function reportSessionLost(err: ApiError, opts: RequestOpts) {
  if (opts.authRedirect !== false && err.isSessionLost) sessionLostHandler?.(err);
}

function reportActivity(opts: RequestOpts) {
  if (opts.authenticated !== false) activityListeners.forEach((l) => l());
}

// ---------------------------------------------------------------------------
// HTTP transport
// ---------------------------------------------------------------------------

interface RequestOpts {
  timeoutMs?: number;
  /** Set false for endpoints that do not need a session (health, signup, signin). */
  authenticated?: boolean;
  /** Set false where the caller handles a 401 itself (e.g. the sign-in page's "already signed in?" probe). */
  authRedirect?: boolean;
  /** Optional caller abort signal (e.g. debounced live offer check). */
  signal?: AbortSignal;
}

async function request(path: string, init: RequestInit = {}, opts: RequestOpts = {}): Promise<unknown> {
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, opts.timeoutMs ?? REQUEST_TIMEOUT_MS);
  const onExternalAbort = () => controller.abort();
  if (opts.signal) {
    if (opts.signal.aborted) {
      clearTimeout(timer);
      throw new DOMException("Aborted", "AbortError");
    }
    opts.signal.addEventListener("abort", onExternalAbort, { once: true });
  }
  const method = (init.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = { Accept: "application/json" };
  if (init.body) headers["Content-Type"] = "application/json";
  // CSRF: every state-changing request carries the custom header (forces a CORS preflight cross-origin).
  if (method !== "GET" && method !== "HEAD") headers[CSRF_HEADER] = "1";
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      method,
      headers,
      credentials: "include",
      signal: controller.signal,
      cache: "no-store",
      redirect: "error",
      referrerPolicy: "strict-origin-when-cross-origin",
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      if (!timedOut && opts.signal?.aborted) throw err;
      throw new ApiError(0, "timeout", "The server took too long to respond.");
    }
    throw new ApiError(0, "network_error", "Could not reach the server.");
  } finally {
    clearTimeout(timer);
    opts.signal?.removeEventListener("abort", onExternalAbort);
  }

  let body: unknown = null;
  const text = await res.text().catch(() => "");
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = null;
    }
  }

  if (!res.ok) {
    const b = typeof body === "object" && body !== null ? (body as Obj) : {};
    let code = typeof b.error === "string" ? b.error : "http_error";
    let detail = typeof b.detail === "string" ? b.detail : `Request failed (HTTP ${res.status}).`;
    if (res.status === 413 && code !== "message_too_long") {
      // v1.2 body cap (64 KiB), which may also come from a proxy with no JSON body.
      code = "payload_too_large";
      detail = "That is too much to send in one go. Shorten it and try again.";
    }
    // Readable cross-origin only if the API sends `Access-Control-Expose-Headers: Retry-After`.
    const retryAfter = res.status === 429 ? parseRetryAfter(res.headers.get("Retry-After")) : null;
    const err = new ApiError(res.status, code, detail, retryAfter);
    reportSessionLost(err, opts);
    throw err;
  }
  reportActivity(opts);
  return body;
}

const httpApi: NegotiationApi = {
  async health() {
    const o = obj(
      await request("/api/health", {}, { timeoutMs: HEALTH_TIMEOUT_MS, authenticated: false, authRedirect: false }),
      "health",
    );
    return { ok: o.ok === true, mode: oneOf(o.mode, MODES, "health.mode") } satisfies HealthResponse;
  },
  async listScenarios() {
    const v = await request("/api/scenarios");
    if (!Array.isArray(v)) bad("scenarios");
    return v.map(pickScenario);
  },
  async createSession(req: CreateSessionRequest) {
    const body: CreateSessionRequest = {
      scenario_id: req.scenario_id,
      agent_role: req.agent_role,
      agent_opens: req.agent_opens,
      ...(req.language ? { language: req.language } : {}),
    };
    return pickSessionView(await request("/api/sessions", { method: "POST", body: JSON.stringify(body) }));
  },
  async getSession(sessionId: string) {
    return pickSessionView(await request(`/api/sessions/${encodeURIComponent(sessionId)}`));
  },
  async sendMessage(sessionId: string, req: SendMessageRequest) {
    const body: SendMessageRequest = {
      message_id: req.message_id,
      text: req.text,
      ...(req.language ? { language: req.language } : {}),
    };
    return pickSessionView(
      await request(`/api/sessions/${encodeURIComponent(sessionId)}/messages`, {
        method: "POST",
        body: JSON.stringify(body),
      }),
    );
  },
  async assist(req: AssistRequest, context?: SessionView | null) {
    try {
      return pickAssist(await request("/api/assist", { method: "POST", body: JSON.stringify(assistBody(req)) }));
    } catch (err) {
      // A server without the helper endpoint answers a generic 404 (not session_not_found).
      // Fall back to the built-in rule-based guide; its replies say mode "mock".
      if (err instanceof ApiError && err.status === 404 && err.code !== "session_not_found") {
        return mockApi.assist({ ...assistBody(req), session_id: null }, context);
      }
      throw err;
    }
  },
};

const httpAuthApi: AuthApi = {
  async signup(req: SignUpRequest) {
    const v = await request(
      "/api/auth/signup",
      { method: "POST", body: JSON.stringify({ email: req.email, display_name: req.display_name, password: req.password }) },
      { timeoutMs: AUTH_TIMEOUT_MS, authenticated: false, authRedirect: false },
    );
    return pickUserEnvelope(v);
  },
  async signin(req: SignInRequest) {
    const v = await request(
      "/api/auth/signin",
      { method: "POST", body: JSON.stringify({ email: req.email, password: req.password }) },
      { timeoutMs: AUTH_TIMEOUT_MS, authenticated: false, authRedirect: false },
    );
    return pickUserEnvelope(v);
  },
  async demo() {
    const v = await request(
      "/api/auth/demo",
      { method: "POST" },
      { timeoutMs: AUTH_TIMEOUT_MS, authenticated: false, authRedirect: false },
    );
    return pickUserEnvelope(v);
  },
  async signout() {
    // Succeeds when already signed out; never redirects (the caller is already leaving).
    await request("/api/auth/signout", { method: "POST" }, { timeoutMs: AUTH_TIMEOUT_MS, authenticated: false, authRedirect: false });
  },
  async signoutAll() {
    await request("/api/auth/signout-all", { method: "POST" }, { timeoutMs: AUTH_TIMEOUT_MS, authenticated: false });
  },
  async me() {
    return pickMe(await request("/api/auth/me", {}, { timeoutMs: AUTH_TIMEOUT_MS }));
  },
  async changePassword(req: ChangePasswordRequest) {
    // A wrong current_password is `401 invalid_credentials`: shown on the form, never a redirect.
    await request(
      "/api/auth/password",
      { method: "POST", body: JSON.stringify({ current_password: req.current_password, new_password: req.new_password }) },
      { timeoutMs: AUTH_TIMEOUT_MS },
    );
  },
  async exportData() {
    return pickExport(await request("/api/auth/export", {}, { timeoutMs: REQUEST_TIMEOUT_MS }));
  },
  async deleteAccount(req: DeleteAccountRequest) {
    // A wrong password is `401 invalid_credentials`: shown in the dialog, never a redirect.
    await request(
      "/api/auth/delete-account",
      { method: "POST", body: JSON.stringify({ password: req.password }) },
      { timeoutMs: AUTH_TIMEOUT_MS, authenticated: false },
    );
  },
};

// ---------------------------------------------------------------------------
// Mock transport (NEXT_PUBLIC_USE_MOCK=1 only): the negotiation mock behind mock auth.
// ---------------------------------------------------------------------------

/** Run a mock call the way the HTTP path would: 401s reach the session-lost handler, successes slide idle. */
async function viaMock<T>(fn: () => Promise<T>, opts: RequestOpts = {}): Promise<T> {
  try {
    if (opts.authenticated !== false) requireMockSession();
    const v = await fn();
    reportActivity(opts);
    return v;
  } catch (e) {
    if (e instanceof ApiError) reportSessionLost(e, opts);
    throw e;
  }
}

const guardedMockApi: NegotiationApi = {
  health: () => mockApi.health(),
  listScenarios: () => viaMock(() => mockApi.listScenarios()),
  createSession: (req) => viaMock(() => mockApi.createSession(req)),
  getSession: (id) => viaMock(() => mockApi.getSession(id)),
  sendMessage: (id, req) => viaMock(() => mockApi.sendMessage(id, req)),
  assist: (req, context) => viaMock(() => mockApi.assist(req, context)),
};

const guardedMockAuthApi: AuthApi = {
  signup: (req) => viaMock(() => mockAuthApi.signup(req), { authenticated: false, authRedirect: false }),
  signin: (req) => viaMock(() => mockAuthApi.signin(req), { authenticated: false, authRedirect: false }),
  demo: () => viaMock(() => mockAuthApi.demo(), { authenticated: false, authRedirect: false }),
  signout: () => viaMock(() => mockAuthApi.signout(), { authenticated: false, authRedirect: false }),
  signoutAll: () => viaMock(() => mockAuthApi.signoutAll(), { authenticated: false }),
  me: () => viaMock(() => mockAuthApi.me()),
  changePassword: (req) => viaMock(() => mockAuthApi.changePassword(req)),
  exportData: () => viaMock(() => mockAuthApi.exportData()),
  deleteAccount: (req) => viaMock(() => mockAuthApi.deleteAccount(req), { authenticated: true }),
};

const httpMlApi: MLApi = {
  async overview(language?: Language) {
    const query = language ? `?language=${encodeURIComponent(language)}` : "";
    return pickMLOverview(await request(`/api/ml/overview${query}`));
  },
  async forecast(req: MLForecastRequest) {
    const body: MLForecastRequest = {
      scenario_id: req.scenario_id,
      season_month: req.season_month,
      lorry_arrivals: req.lorry_arrivals,
      rainfall_index: req.rainfall_index,
      fuel_index: req.fuel_index,
      spoilage_hours: req.spoilage_hours,
      bay_occupancy_pct: req.bay_occupancy_pct,
      ...(req.language ? { language: req.language } : {}),
    };
    return pickMLForecast(await request("/api/ml/forecast", { method: "POST", body: JSON.stringify(body) }));
  },
  async checkOffer(req: MLOfferCheckRequest, opts?: { signal?: AbortSignal }) {
    const body: MLOfferCheckRequest = {
      scenario_id: req.scenario_id,
      proposed_unit_price: req.proposed_unit_price,
      quantity: req.quantity,
      role: req.role,
      ...(req.turn_number !== undefined ? { turn_number: req.turn_number } : {}),
      ...(req.language ? { language: req.language } : {}),
    };
    return pickMLOfferCheck(
      await request(
        "/api/ml/check-offer",
        { method: "POST", body: JSON.stringify(body) },
        { timeoutMs: 10_000, authRedirect: false, signal: opts?.signal },
      ),
    );
  },
  async datasetSample(limit = 25, scenarioId?: string) {
    const params = new URLSearchParams();
    params.set("limit", String(limit));
    if (scenarioId) params.set("scenario_id", scenarioId);
    return pickMLDatasetSample(await request(`/api/ml/dataset/sample?${params.toString()}`));
  },
};

const guardedMockMlApi: MLApi = {
  overview: (language) => viaMock(() => mockMlApi.overview(language)),
  forecast: (req) => viaMock(() => mockMlApi.forecast(req)),
  checkOffer: (req, opts) => viaMock(() => mockMlApi.checkOffer(req, opts), { authRedirect: false }),
  datasetSample: (limit, scenarioId) => viaMock(() => mockMlApi.datasetSample(limit, scenarioId)),
};

// ---------------------------------------------------------------------------
// Public surface
// ---------------------------------------------------------------------------

const TRANSPORT: Transport = DEMO_MODE ? { kind: "mock" } : { kind: "backend" };

/** Kept async for callers written against the old detecting transport. */
export function getTransport(): Promise<Transport> {
  return Promise.resolve(TRANSPORT);
}

export const api: NegotiationApi = DEMO_MODE
  ? { ...guardedMockApi, assist: (req, context) => guardedMockApi.assist(assistBody(req), context) }
  : { ...httpApi, assist: (req, context) => httpApi.assist(assistBody(req), context) };

export const authApi: AuthApi = DEMO_MODE ? guardedMockAuthApi : httpAuthApi;

export const mlApi: MLApi = DEMO_MODE ? guardedMockMlApi : httpMlApi;

/**
 * `GET /api/auth/me` without the global session-lost redirect, for pages that handle 401
 * themselves (the sign-in page checks whether you are already signed in).
 */
export async function probeMe(): Promise<MeResponse> {
  if (DEMO_MODE) return viaMock(() => mockAuthApi.me(), { authRedirect: false });
  return pickMe(await request("/api/auth/me", {}, { timeoutMs: AUTH_TIMEOUT_MS, authRedirect: false }));
}

/**
 * Authenticated JSON request for feature clients (lib/market-api.ts): same cookies, CSRF header,
 * 401 -> sign-in redirect, idle slide and ApiError shape as every other call. Backend only: in
 * demo mode it fails with a plain message, because the in-browser mock has no such endpoints.
 */
export async function requestJson(path: string, init: { method?: "GET" | "POST"; body?: unknown } = {}): Promise<unknown> {
  if (DEMO_MODE) {
    return viaMock(() =>
      Promise.reject(new ApiError(404, "demo_unavailable", "This needs the live server. Demo mode has no market data.")),
    );
  }
  return request(path, init.body === undefined ? { method: init.method } : { method: init.method, body: JSON.stringify(init.body) });
}

export { ApiError };
