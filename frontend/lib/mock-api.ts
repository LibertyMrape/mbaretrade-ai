// In-browser mock of the v1 API (docs/api-contracts.md) for frontend development
// and demos (NEXT_PUBLIC_USE_MOCK=1 only). It returns only contract types and invents no hidden fields.
//
// The mock agent's behaviour is derived ONLY from public scenario data
// (market_low / market_high). It has no reservation price, no max_qty, no story
// and no brief kind. It is not the real agent and its results are not evidence
// of real agent behaviour.

import { ApiError } from "./errors";
import {
  MAX_PASSWORD_CHARS,
  MIN_PASSWORD_CHARS,
  containsEmail,
  displayNameError,
  emailShapeError,
  isCommonPassword,
  normaliseEmail,
  passwordLength,
} from "./auth/password-policy";
import { formatMoney, fromCents, multiplyMoney, toCents } from "./money";
import {
  MAX_ASSIST_QUESTION_CHARS,
  MAX_MESSAGE_CHARS,
  type ActionType,
  type AssistRequest,
  type AssistResponse,
  type AccountExport,
  type ChangePasswordRequest,
  type CreateSessionRequest,
  type DeleteAccountRequest,
  type HealthResponse,
  type Language,
  type MeResponse,
  type MLDatasetSampleResponse,
  type MLForecastRequest,
  type MLForecastResponse,
  type MLOfferCheckRequest,
  type MLOfferCheckResponse,
  type MLOverviewResponse,
  type SignInRequest,
  type SignUpRequest,
  type SmartCityBayPulse,
  type User,
  type ScenarioPublic,
  type SendMessageRequest,
  type SessionView,
  type Terms,
  type TranscriptEntry,
} from "./types";

export interface NegotiationApi {
  health(): Promise<HealthResponse>;
  listScenarios(): Promise<ScenarioPublic[]>;
  createSession(req: CreateSessionRequest): Promise<SessionView>;
  getSession(sessionId: string): Promise<SessionView>;
  sendMessage(sessionId: string, req: SendMessageRequest): Promise<SessionView>;
  /**
   * `context` is client-only: the public SessionView already on screen. It is never sent to the
   * server; the built-in guide uses it to say where the negotiation stands.
   */
  assist(req: AssistRequest, context?: SessionView | null): Promise<AssistResponse>;
}

const MOCK_SCENARIOS: ScenarioPublic[] = [
  {
    id: "MOCK-01",
    item: "Potatoes",
    unit: "15 kg pocket",
    currency: "USD",
    market_low: "7.00",
    market_high: "10.00",
    market_guide: "Mock data. Wholesale pockets at Mbare usually trade in this band.",
  },
  {
    id: "MOCK-02",
    item: "Tomatoes",
    unit: "crate (~30 kg)",
    currency: "USD",
    market_low: "8.00",
    market_high: "14.00",
    market_guide: "Mock data. Prices swing with ripeness and the time of day.",
  },
  {
    id: "MOCK-03",
    item: "Sugar beans",
    unit: "50 kg bag",
    currency: "ZiG",
    market_low: "1200.00",
    market_high: "1650.00",
    market_guide: "Mock data. Graded, dry beans; quoted per bag in ZiG.",
  },
  {
    id: "MOCK-04",
    item: "Covo (leafy greens)",
    unit: "bundle",
    currency: "USD",
    market_low: "0.50",
    market_high: "1.00",
    market_guide: "Mock data. Bundles sold by the dozen to vendors.",
  },
];

const MAX_SESSIONS = 50;
const MAX_OPPONENT_TURNS = 10;
const DEFAULT_QTY = 10;

interface MockSession {
  view: SessionView;
  seenMessageIds: Set<string>;
  opponentTurns: number;
  language: Language;
}

const sessions = new Map<string, MockSession>();

function delay<T>(value: T, ms = 350 + Math.floor(Math.random() * 400)): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(value), ms));
}

function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v)) as T;
}

function nowIso(): string {
  return new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
}

function uuid(): string {
  return crypto.randomUUID();
}

function makeTerms(s: ScenarioPublic, unitCents: number, quantity: number): Terms {
  const unit_price = fromCents(unitCents);
  return {
    unit_price,
    currency: s.currency,
    quantity,
    unit: s.unit,
    total: multiplyMoney(unit_price, quantity),
  };
}

/** Public-data anchors: buyer opens at market_low, seller at market_high; both concede toward the midpoint. */
function anchors(s: ScenarioPublic, role: SessionView["agent_role"]) {
  const low = toCents(s.market_low) ?? 0;
  const high = toCents(s.market_high) ?? low;
  const mid = Math.floor((low + high) / 2);
  const open = role === "buyer" ? low : high;
  const step = Math.max(1, Math.round(Math.abs(mid - open) / 4));
  return { open, mid, step };
}

function nextAgentCents(s: ScenarioPublic, view: SessionView): number {
  const { open, mid, step } = anchors(s, view.agent_role);
  const prev = view.current_offers.agent ? toCents(view.current_offers.agent.unit_price) : null;
  if (prev === null) return open;
  return view.agent_role === "buyer" ? Math.min(mid, prev + step) : Math.max(mid, prev - step);
}

const QTY_RE = /(\d{1,6})\s*(?:x\b|units?\b|pockets?\b|bags?\b|crates?\b|bundles?\b|pcs\b)/i;
const PRICE_MARKED_RE = /(?:us\$|\$|usd|zig|@|\bat\b|\bfor\b)\s*(\d{1,7}(?:\.\d{1,2})?)/i;
const ANY_NUMBER_RE = /\d{1,7}(?:\.\d{1,2})?/g;

/** Very small heuristic parser for the mock. The real backend owns real parsing. */
function parseOpponent(text: string): { priceCents: number | null; quantity: number | null } {
  const qm = QTY_RE.exec(text);
  const quantity = qm ? Number(qm[1]) : null;
  let priceStr: string | null = PRICE_MARKED_RE.exec(text)?.[1] ?? null;
  if (priceStr === null) {
    const nums = (text.match(ANY_NUMBER_RE) ?? []).filter((n) => !qm || n !== qm[1]);
    priceStr = nums.length > 0 ? nums[0] : null;
  }
  const priceCents = priceStr !== null ? toCents(priceStr) : null;
  return {
    priceCents: priceCents !== null && priceCents > 0 ? priceCents : null,
    quantity: quantity !== null && quantity > 0 ? quantity : null,
  };
}

function money(s: ScenarioPublic, cents: number): string {
  return `${s.currency === "USD" ? "US$" : "ZiG"} ${fromCents(cents)}`;
}

function agentEntry(text: string, action: ActionType, terms: Terms | null): TranscriptEntry {
  return { message_id: uuid(), speaker: "agent", text, action, terms, at: nowIso() };
}

function openingLine(s: ScenarioPublic, view: SessionView, t: Terms, lang: Language): string {
  const unitPrice = money(s, toCents(t.unit_price) ?? 0);
  const total = money(s, toCents(t.total) ?? 0);
  const item = s.item.toLowerCase();
  if (lang === "sn") {
    return view.agent_role === "buyer"
      ? `Mangwanani. Ndiri kutenga ${item} nhasi. Ndinokwanisa kupa ${unitPrice} pa${s.unit} zve${t.quantity}, ${total} pamwe chete.`
      : `Tine ${item} zvakanaka chaizvo nhasi. ${unitPrice} pa${s.unit}, ${t.quantity} ne${total} pamwe chete.`;
  }
  if (lang === "nd") {
    return view.agent_role === "buyer"
      ? `Livuke njani. Ngiyathenga i-${item} lamhlanje. Nginganika i-${unitPrice} nge-${s.unit} ze-${t.quantity}, ${total} sekukonke.`
      : `Sile-${item} enhle kakhulu lamhlanje. I-${unitPrice} nge-${s.unit}, ${t.quantity} nge-${total} sekukonke.`;
  }
  return view.agent_role === "buyer"
    ? `Morning. I'm buying ${item} today. I can offer ${unitPrice} per ${s.unit} for ${t.quantity}, ${total} in total.`
    : `Good ${item} here, fresh this morning. ${unitPrice} per ${s.unit}, ${t.quantity} for ${total}.`;
}

function respond(session: MockSession, text: string, lang: Language): TranscriptEntry {
  const { view } = session;
  const s = view.scenario;
  const lower = text.toLowerCase();
  const { priceCents, quantity } = parseOpponent(text);
  const qty = quantity ?? view.current_offers.opponent?.quantity ?? view.current_offers.agent?.quantity ?? DEFAULT_QTY;

  if (/\b(no deal|walk away|walking away|goodbye|forget it|hapana dhiri|ndiri kuenda|rega zvako|alikho idili|ngiyahamba|yekela)\b/.test(lower)) {
    view.status = "ended_no_deal";
    const msg =
      lang === "sn"
        ? "Zvanzwisisika. Hapana dhiri nhasi. Maita basa nenguva yenyu."
        : lang === "nd"
          ? "Kuzwakele. Alikho idili lamhlanje. Ngiyabonga ngesikhathi sakho."
          : "Understood. No deal this time. Thank you for your time.";
    return agentEntry(msg, "REJECT", null);
  }

  // Opponent accepts the agent's standing offer (mirrors record_opponent_acceptance).
  const isNegated =
    /\b(?:(?:no|not|don'?t|do\s+not|won'?t|can'?t|cannot|never)\s+(?:a\s+)?(?:deal|accept|agree)|handibvumi|hatibvumi|handisati|hatisati|handina|hatina|handisi|haisi|handidi|kwete|aiwa|hapana|hakuna|hazviite|angivumi|asivumi|kangivumi|kasivumi|angivumanga|angifuni|angikabi|asikabi|angitshongo|angishongo|hatshi|hayi|cha|akula|akuladili|alikho|akukho)\b/i.test(
      lower,
    );
  const isQuestionOrConditional =
    /\?|\b(?:here|yini|na|rini|nini|if|unless|only\s+if|provided|kana|nxa|uma)\b/i.test(lower);
  if (
    priceCents === null &&
    view.current_offers.agent &&
    !isNegated &&
    !isQuestionOrConditional &&
    /\b(deal|accept(ed)?|agreed|done|ndinobvuma|ndabvuma|tinobvuma|tabvuma|tabvumirana|dhiri|ngiyavuma|ngivumile|siyavuma|sivumile|sivumelene|i?dili)\b/.test(lower)
  ) {
    const t = view.current_offers.agent;
    view.status = "agreed";
    view.agreement = t;
    const p = money(s, toCents(t.unit_price) ?? 0);
    const msg =
      lang === "sn"
        ? `Zvabvumiranwa: ${t.quantity} x ${t.unit} pa${p}. Zvafadza kushanda nemi.`
        : lang === "nd"
          ? `Kuvunyelwene: ${t.quantity} x ${t.unit} nge-${p}. Kuyathokozisa ukusebenza lawe.`
          : `Agreed: ${t.quantity} x ${t.unit} at ${p}. Pleasure doing business.`;
    return agentEntry(msg, "ACCEPT", t);
  }

  if (priceCents === null) {
    const msg =
      lang === "sn"
        ? `Ndine urombo, mutengo upi pa${s.unit} wauri kutaura, uye zvingani?`
        : lang === "nd"
          ? `Uxolo, utsho yiphi intengo nge-${s.unit}, njalo zingaki?`
          : `Sorry, what price per ${s.unit} are you proposing, and for how many?`;
    return agentEntry(msg, "REQUEST_CLARIFICATION", view.current_offers.agent);
  }

  const opponentTerms = makeTerms(s, priceCents, qty);
  view.current_offers.opponent = opponentTerms;

  const counter = nextAgentCents(s, view);
  const acceptable = view.agent_role === "buyer" ? priceCents <= counter : priceCents >= counter;
  if (acceptable) {
    view.status = "agreed";
    view.agreement = opponentTerms;
    const p = money(s, priceCents);
    const tot = money(s, toCents(opponentTerms.total) ?? 0);
    const msg =
      lang === "sn"
        ? `Izvozvo zvinoshanda. ${qty} x ${s.unit} pa${p}, ${tot} pamwe chete. Dhiri.`
        : lang === "nd"
          ? `Lokho kuyasebenza. ${qty} x ${s.unit} nge-${p}, ${tot} sekukonke. Idili.`
          : `That works. ${qty} x ${s.unit} at ${p}, ${tot} total. Deal.`;
    return agentEntry(msg, "ACCEPT", opponentTerms);
  }

  if (session.opponentTurns >= MAX_OPPONENT_TURNS) {
    view.status = "ended_no_deal";
    const msg =
      lang === "sn"
        ? "Takasiyana zvakanyanya. Ndichasiya zvakadaro."
        : lang === "nd"
          ? "Sihlukene kakhulu. Ngizatshiya kunjalo."
          : "We are too far apart. I'll leave it here.";
    return agentEntry(msg, "REJECT", null);
  }

  const counterTerms = makeTerms(s, counter, qty);
  view.current_offers.agent = counterTerms;
  const pOpp = money(s, priceCents);
  const pCounter = money(s, counter);
  let line: string;
  if (lang === "sn") {
    line =
      view.agent_role === "buyer"
        ? `${pOpp} yakawandisa kwandiri. Ndinokwanisa kusvika pa${pCounter} pa${s.unit} zve${qty}.`
        : `Handikwanisi kuzvitengesa pa${pOpp}. Pandinogona kusvika ndi${pCounter} pa${s.unit} zve${qty}.`;
  } else if (lang === "nd") {
    line =
      view.agent_role === "buyer"
        ? `I-${pOpp} iyabiza kakhulu kimi. Ngingafika ku-${pCounter} nge-${s.unit} ze-${qty}.`
        : `Angeke ngikuthengise nge-${pOpp}. Engingenelisa khona yi-${pCounter} nge-${s.unit} ze-${qty}.`;
  } else {
    line =
      view.agent_role === "buyer"
        ? `${pOpp} is too steep for me. I can go to ${pCounter} per ${s.unit} for ${qty}.`
        : `I can't let them go at ${pOpp}. Best I can do is ${pCounter} per ${s.unit} for ${qty}.`;
  }
  return agentEntry(line, "COUNTEROFFER", counterTerms);
}

function getOr404(sessionId: string): MockSession {
  const s = sessions.get(sessionId);
  if (!s) throw new ApiError(404, "session_not_found", "That session does not exist (mock sessions reset when the page reloads).");
  return s;
}

export const mockApi: NegotiationApi = {
  async health() {
    return delay({ ok: true, mode: "mock" as const }, 50);
  },

  async listScenarios() {
    return delay(clone(MOCK_SCENARIOS));
  },

  async createSession(req) {
    const scenario = MOCK_SCENARIOS.find((x) => x.id === req.scenario_id);
    if (!scenario) throw new ApiError(404, "scenario_not_found", "Unknown scenario.");
    if (req.agent_role !== "buyer" && req.agent_role !== "seller") {
      throw new ApiError(422, "invalid_request", "agent_role must be buyer or seller.");
    }
    if (sessions.size >= MAX_SESSIONS) throw new ApiError(429, "too_many_sessions", "Too many open sessions. Try again later.");

    const view: SessionView = {
      session_id: uuid(),
      scenario: clone(scenario),
      agent_role: req.agent_role,
      status: "active",
      turn: 0,
      transcript: [],
      current_offers: { agent: null, opponent: null },
      agreement: null,
      mode: "mock",
    };
    const lang: Language = req.language ?? "en";
    if (req.agent_opens) {
      const t = makeTerms(scenario, nextAgentCents(scenario, view), DEFAULT_QTY);
      view.current_offers.agent = t;
      view.transcript.push(agentEntry(openingLine(scenario, view, t, lang), "COUNTEROFFER", t));
      view.turn = view.transcript.length;
    }
    sessions.set(view.session_id, { view, seenMessageIds: new Set(), opponentTurns: 0, language: lang });
    return delay(clone(view));
  },

  async getSession(sessionId) {
    return delay(clone(getOr404(sessionId).view), 150);
  },

  async sendMessage(sessionId, req) {
    const session = getOr404(sessionId);
    if (session.seenMessageIds.has(req.message_id)) return delay(clone(session.view), 150);
    if (session.view.status !== "active") throw new ApiError(409, "session_closed", "This negotiation has ended.");
    if (typeof req.text !== "string" || req.text.trim().length === 0) {
      throw new ApiError(422, "invalid_request", "Message text is required.");
    }
    if (req.text.length > MAX_MESSAGE_CHARS) {
      throw new ApiError(413, "message_too_long", `Messages are limited to ${MAX_MESSAGE_CHARS} characters.`);
    }

    session.seenMessageIds.add(req.message_id);
    session.opponentTurns += 1;
    const opponentIndex = session.view.transcript.length;
    session.view.transcript.push({
      message_id: req.message_id,
      speaker: "opponent",
      text: req.text,
      action: null,
      terms: null,
      at: nowIso(),
    });
    if (req.language) session.language = req.language;
    const reply = respond(session, req.text, session.language);
    // Opponent entry carries the terms the agent understood (if any).
    const understood = session.view.current_offers.opponent;
    const parsed = parseOpponent(req.text).priceCents !== null;
    session.view.transcript[opponentIndex].terms = parsed ? understood : null;
    session.view.transcript.push(reply);
    session.view.turn = session.view.transcript.length;
    return delay(clone(session.view), 600 + Math.floor(Math.random() * 600));
  },

  async assist(req, context) {
    const own = req.session_id ? (sessions.get(req.session_id)?.view ?? null) : null;
    return delay(mockAssist(req, own ?? context ?? null), 300);
  },
};

// ---------------------------------------------------------------------------
// Rule-based help assistant. Uses only the static app guide and the public
// SessionView. It never accepts anything and never drafts "I accept" text.
// ---------------------------------------------------------------------------

const GUIDE: { match: RegExp; answer: string; suggestions: string[] }[] = [
  {
    match: /zig|currenc|usd|dollar/i,
    answer:
      "ZiG (Zimbabwe Gold) is Zimbabwe's local currency. Each stall is priced in either US dollars or ZiG, and the app never converts between them. Every price you see is shown with its currency.",
    suggestions: ["What does per unit mean?", "How do I make a counter-offer?"],
  },
  {
    match: /bind|binding|commit|undo/i,
    answer:
      "Nothing is binding until one side accepts the other's exact offer. If you say “I accept”, you agree to the agent's standing offer, and that cannot be undone. The app asks you to confirm first.",
    suggestions: ["How do I make a counter-offer?", "How do I walk away?"],
  },
  {
    match: /counter|offer|price|lower|higher|haggle|bargain/i,
    answer:
      "A counter-offer is your own price. Write it in plain words with a price per unit and a quantity, for example “For 16, I can do US$10.50 each”. The agent replies with its own price, and the rail at the top shows how far apart you are.",
    suggestions: ["What does the price rail show?", "Is anything binding yet?"],
  },
  {
    match: /walk|leave|quit|stop|no deal/i,
    answer:
      "To walk away, tell the agent you are leaving, for example “No deal, I am walking away”. The negotiation then ends with no deal and nothing binds either side.",
    suggestions: ["How do I start a new negotiation?", "Is anything binding yet?"],
  },
  {
    match: /per unit|unit|pocket|crate|bag|quantity/i,
    answer:
      "Prices are per unit: one pocket, crate, bag or bottle, as named on the stall. The total is the unit price times the quantity, and the app always shows both.",
    suggestions: ["How do I make a counter-offer?", "What is ZiG?"],
  },
  {
    match: /rail|chart|apart|gap/i,
    answer:
      "The price rail plots every price named so far: the agent's on the top lane and yours on the bottom lane. The label in the middle says how far apart the latest offers are.",
    suggestions: ["How do I make a counter-offer?", "Is anything binding yet?"],
  },
  {
    match: /reservation|limit|secret|lowest|highest|bottom line|private/i,
    answer:
      "I can't see the agent's private limit or brief, and neither can this app. I only see what is on your screen: the stall, the messages and the prices named so far.",
    suggestions: ["How do I make a counter-offer?", "What does the price rail show?"],
  },
];

const FALLBACK = {
  answer:
    "I'm the Guide. I explain how this app works: picking a stall, making offers, what is binding, and how to finish. I can't make deals or see anyone's private numbers. What would you like to know?",
  suggestions: ["How do I make a counter-offer?", "Is anything binding yet?", "What is ZiG?"],
};

function mockAssist(req: AssistRequest, view: SessionView | null): AssistResponse {
  const lang: Language = req.language ?? "en";
  const q = typeof req.question === "string" ? req.question.trim() : "";
  if (q.length === 0) throw new ApiError(422, "invalid_request", "Ask a question first.");
  if (q.length > MAX_ASSIST_QUESTION_CHARS) {
    throw new ApiError(413, "message_too_long", `Questions are limited to ${MAX_ASSIST_QUESTION_CHARS} characters.`);
  }

  if (lang === "sn") {
    let answer =
      "Ndini Mubatsiri. Ndinotsanangura mashandiro epurogiramu iyi: kusarudza chitoro, kudzosera mutengo, zvakachengetedzwa uye mapedzero edhiri. Handioni nhamba dzakavanzika dzeAI. Chii chaunoda kuziva?";
    let draft: string | null = null;
    if (/peji|nhanho|tsanangur/i.test(q)) {
      answer = view
        ? "1) Kumusoro kune mutsetse wemitengo unoratidza mutengo weAI newako. 2) Pakati ndipo paunoverengera hurukuro. 3) Pazasi ndipo paunonyora kana kutaura mutengo wako. Hapana chasungwa kusvikira wasimbisa dhiri."
        : "1) Sarudza chitoro chine chigadzirwa chaunoda. 2) Sarudza kana uri kutenga kana kutengesa, uye kuti ndiani anotanga. 3) Dzvanya “Tanga kutaura mutengo” kuti mutange.";
    } else if (/zig|mari|usd|dhora/i.test(q)) {
      answer =
        "ZiG (Zimbabwe Gold) imari yemuno muZimbabwe. Chitoro chega chega chine mutengo wemadhora eUS kana weZiG, uye purogiramu haishanduri pakati pemari mbiri idzi.";
    } else if (/sung|bind|bvum/i.test(q)) {
      answer =
        "Hapana chasungwa kusvikira mumwe abvuma mutengo chaiwo wemumwe. Ukanyora “Ndinobvuma”, purogiramu inotanga yakubvunza kuti usimbise zvibvumirano zvisati zvatumirwa.";
    } else if (/dzoser|mutengo|taur/i.test(q)) {
      answer =
        "Kuti udzosere mutengo, nyora mutengo pachinhu chimwe chete neuwandu, semuenzaniso “Pa 16, ndinokwanisa USD 10.50 imwe neimwe”. Unogonawo kushandisa bhatani rekuti Dzosera mutengo.";
      if (view && view.status === "active") {
        draft = "Ungadero here kudzikisa mutengo pachinhu chimwe chete?";
      }
    } else if (view && /papi|svika|mamiriro|rubatsiro/i.test(q)) {
      const a = view.current_offers.agent;
      if (view.status === "agreed" && view.agreement) {
        answer = `Dhiri rako rabvumiranwa pa${formatMoney(view.agreement.unit_price, view.agreement.currency)} pa${view.agreement.unit}, ${formatMoney(view.agreement.total, view.agreement.currency)} pamwe chete.`;
      } else if (view.status === "ended_no_deal") {
        answer = "Kutaurirana uku kwapera pasina dhiri, saka hapana chasungwa. Tanga kutaurirana kutsva kuti uedze zvakare.";
      } else if (a) {
        answer = `Mutengo weAI uripo ndi${formatMoney(a.unit_price, a.currency)} pa${a.unit} zve${a.quantity}. Hapana chasungwa parizvino. Unogona kudzosera mutengo, kubvuma kana kuenda.`;
      } else {
        answer = "Hapana mutengo uripo parizvino. Tanga nekupa mutengo pachinhu chimwe chete neuwandu.";
      }
    }
    return {
      answer,
      suggestions: ["Nditsanangurire peji rino nhanho nenhanho", "Ndinodzosera mutengo sei?", "Chii chinonzi ZiG?"],
      draft_message: draft,
      mode: "mock",
    };
  }

  if (lang === "nd") {
    let answer =
      "NginguMsizi. Ngichaza ukuthi uhlelo lolu lusebenza njani: ukukhetha isitolo, ukuphindisa intengo, okubophayo kanye lokuqeda idili. Angiboni izinombolo ezifihliweyo ze-AI. Ufuna ukwazi ini?";
    let draft: string | null = null;
    if (/khasi|sinyathelo|chaz/i.test(q)) {
      answer = view
        ? "1) Phezulu kulomgca wentengo otshengisa intengo ye-AI leyakho. 2) Phakathi yilapho obala khona ingxoxo. 3) Ngaphansi yilapho obhala kumbe ukhuluma khona intengo yakho. Kakukho okubophayo ungakaqinisekisi idili."
        : "1) Khetha isitolo esilokudla okufunayo. 2) Khetha ukuthi uyathenga kumbe uyathengisa, lokuthi ngubani oqalayo. 3) Cindezela u-“Qala ukuxoxisana”.";
    } else if (/zig|mali|usd|dola/i.test(q)) {
      answer =
        "I-ZiG (Zimbabwe Gold) yimali yakuleli eZimbabwe. Isitolo ngasinye silintengo yamadola e-US kumbe eye-ZiG, njalo uhlelo kalutshintshi phakathi kwemali lezi.";
    } else if (/boph|bind|vum/i.test(q)) {
      answer =
        "Kakukho okubophayo aze omunye avume intengo eqondileyo yomunye. Ungabhala u-“Ngiyavuma”, uhlelo luqala lukubuze ukuthi uqinisekise izivumelwano kungakathunyelwa lutho.";
    } else if (/phindis|ntengo|xox/i.test(q)) {
      answer =
        "Ukuze uphindise intengo, bhala intengo yento eyodwa kanye lenani, isibonelo “Nge 16, ngingenelisa USD 10.50 ngayinye”. Ungasebenzisa futhi iqhosha elithi Phindisa intengo.";
      if (view && view.status === "active") {
        draft = "Ungangcono yini ngentengo yento eyodwa?";
      }
    } else if (view && /ngaphi|kumi|simo|sizo/i.test(q)) {
      const a = view.current_offers.agent;
      if (view.status === "agreed" && view.agreement) {
        answer = `Idili lakho livunyelwene nge-${formatMoney(view.agreement.unit_price, view.agreement.currency)} nge-${view.agreement.unit}, ${formatMoney(view.agreement.total, view.agreement.currency)} sekukonke.`;
      } else if (view.status === "ended_no_deal") {
        answer = "Ukuxoxisana lokhu kuphele kungeladili, ngakho kakukho okubophayo. Qala okutsha ukuze uzame futhi.";
      } else if (a) {
        answer = `Intengo ye-AI ekhona yi-${formatMoney(a.unit_price, a.currency)} nge-${a.unit} ze-${a.quantity}. Kakukho okubophayo okwamanje. Ungaphindisa intengo, uvume kumbe uhambe.`;
      } else {
        answer = "Kayikabekwa intengo okwamanje. Qala ngokubeka intengo yento eyodwa kanye lenani.";
      }
    }
    return {
      answer,
      suggestions: ["Ngichazele lelikhasi isinyathelo ngesinyathelo", "Ngingaphindisa njani intengo?", "Kuyini i-ZiG?"],
      draft_message: draft,
      mode: "mock",
    };
  }

  const hit = GUIDE.find((g) => g.match.test(q)) ?? FALLBACK;
  let answer = hit.answer;
  let draft: string | null = null;

  if (/step by step|explain this screen/i.test(q)) {
    answer = view
      ? "1) At the top, the price rail shows the agent's prices and yours. 2) In the middle is your conversation. 3) At the bottom, type or speak your offer, or tap a quick reply. Nothing binds until you confirm a deal."
      : "1) Pick a produce stall from the list. 2) Choose whether you are buying or selling and who names the first price. 3) Press “Start haggling” to open the negotiation.";
  } else if (view && /where|status|stand|now|happen|lost|help/i.test(q)) {
    const a = view.current_offers.agent;
    if (view.status === "agreed" && view.agreement) {
      answer = `Your deal is agreed at ${formatMoney(view.agreement.unit_price, view.agreement.currency)} per ${view.agreement.unit}, ${formatMoney(view.agreement.total, view.agreement.currency)} in total. Start a new negotiation to trade again.`;
    } else if (view.status === "ended_no_deal") {
      answer = "This negotiation ended with no deal, so nothing binds. Start a new negotiation to try again.";
    } else if (a) {
      answer = `The agent's standing offer is ${formatMoney(a.unit_price, a.currency)} per ${a.unit} for ${a.quantity}. Nothing is binding yet. You can make a counter-offer, accept, or walk away.`;
    } else {
      answer = "No price is on the table yet. Make an opening offer with a price per unit and a quantity.";
    }
  }
  if (view && view.status === "active" && /counter|offer|what (do|should) i (say|write)/i.test(q)) {
    const qty = view.current_offers.agent?.quantity ?? view.current_offers.opponent?.quantity;
    draft = qty ? `Could you do better on the price for ${qty}?` : "What is your best price per unit?";
  }
  return { answer, suggestions: hit.suggestions.slice(0, 3), draft_message: draft, mode: "mock" };
}

// ---------------------------------------------------------------------------
// Mock authentication. Used ONLY when NEXT_PUBLIC_USE_MOCK=1, and the UI then shows a
// "Demo mode – not secure" badge. It emulates the v1.1 auth contract's shapes and errors
// so the screens can be built and demoed without a backend. It is NOT security:
//   - accounts live in this tab's sessionStorage (gone when the tab closes);
//   - passwords are kept as a SHA-256 digest with a fixed demo salt: fine for a demo,
//     nothing else;
//   - "sessions" are a timestamp in sessionStorage, not an HttpOnly cookie.
// ---------------------------------------------------------------------------

export interface AuthApi {
  signup(req: SignUpRequest): Promise<User>;
  signin(req: SignInRequest): Promise<User>;
  signout(): Promise<void>;
  signoutAll(): Promise<void>;
  me(): Promise<MeResponse>;
  changePassword(req: ChangePasswordRequest): Promise<void>;
  exportData(): Promise<AccountExport>;
  deleteAccount(req: DeleteAccountRequest): Promise<void>;
  /** One-click throwaway guest account (backend DEMO_MODE=true, or the in-browser mock). */
  demo(): Promise<User>;
}

const MOCK_AUTH_KEY = "mbaretrade.mock.auth";
const MOCK_IDLE_S = (() => {
  const n = Number(process.env.NEXT_PUBLIC_MOCK_IDLE_TIMEOUT_S);
  return Number.isFinite(n) && n >= 60 && n <= 3600 ? n : 15 * 60;
})();
const MOCK_ABSOLUTE_S = 8 * 60 * 60;
const MOCK_MAX_FAILS = 5;
const MOCK_LOCK_S = 15 * 60;

interface MockAccount extends User {
  pwDigest: string;
  fails: number[];
  lockedUntil: number;
}
interface MockAuthState {
  accounts: MockAccount[];
  session: { userId: string; createdAt: number; lastSeen: number } | null;
}

function loadAuth(): MockAuthState {
  try {
    const raw = window.sessionStorage.getItem(MOCK_AUTH_KEY);
    if (raw) {
      const v = JSON.parse(raw) as MockAuthState;
      if (Array.isArray(v.accounts)) return v;
    }
  } catch {
    /* fall through */
  }
  return { accounts: [], session: null };
}

function saveAuth(s: MockAuthState): void {
  try {
    window.sessionStorage.setItem(MOCK_AUTH_KEY, JSON.stringify(s));
  } catch {
    /* demo only */
  }
}

async function digest(password: string): Promise<string> {
  const bytes = new TextEncoder().encode(`mbaretrade-mock:${password.normalize("NFKC")}`);
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, "0")).join("");
}

function publicUser(a: MockAccount): User {
  return { id: a.id, email: a.email, display_name: a.display_name, created_at: a.created_at };
}

function policyError(password: string, email: string): string | null {
  const len = passwordLength(password);
  if (len < MIN_PASSWORD_CHARS) return `Use at least ${MIN_PASSWORD_CHARS} characters.`;
  if (len > MAX_PASSWORD_CHARS) return `Use at most ${MAX_PASSWORD_CHARS} characters.`;
  if (isCommonPassword(password)) return "That password is too common. Choose something less predictable.";
  if (containsEmail(password, email)) return "Your password must not contain your email address.";
  return null;
}

/** Throws 401 like the real API when there is no live mock session; otherwise slides idle. */
export function requireMockSession(): MockAccount {
  const s = loadAuth();
  const now = Date.now();
  if (!s.session) throw new ApiError(401, "unauthenticated", "Sign in to continue.");
  if (now - s.session.lastSeen > MOCK_IDLE_S * 1000 || now - s.session.createdAt > MOCK_ABSOLUTE_S * 1000) {
    s.session = null;
    saveAuth(s);
    throw new ApiError(401, "session_expired", "Your session expired, please sign in again.");
  }
  const account = s.accounts.find((a) => a.id === s.session!.userId);
  if (!account) {
    s.session = null;
    saveAuth(s);
    throw new ApiError(401, "unauthenticated", "Sign in to continue.");
  }
  s.session.lastSeen = now;
  saveAuth(s);
  return account;
}

export const mockAuthApi: AuthApi = {
  async signup(req) {
    const email = normaliseEmail(req.email);
    const shape = emailShapeError(email) ?? displayNameError(req.display_name);
    if (shape) throw new ApiError(422, "invalid_request", shape);
    const weak = policyError(req.password, email);
    if (weak) throw new ApiError(422, "weak_password", weak);
    const s = loadAuth();
    if (s.accounts.some((a) => a.email === email)) {
      throw new ApiError(409, "email_taken", "An account with this email already exists.");
    }
    const account: MockAccount = {
      id: uuid(),
      email,
      display_name: req.display_name.trim(),
      created_at: nowIso(),
      pwDigest: await digest(req.password),
      fails: [],
      lockedUntil: 0,
    };
    s.accounts.push(account);
    s.session = { userId: account.id, createdAt: Date.now(), lastSeen: Date.now() };
    saveAuth(s);
    return delay(publicUser(account), 400);
  },

  async signin(req) {
    const email = normaliseEmail(req.email);
    const s = loadAuth();
    const account = s.accounts.find((a) => a.email === email);
    const d = await digest(req.password);
    const now = Date.now();
    if (account && account.lockedUntil > now) {
      const retry = Math.ceil((account.lockedUntil - now) / 1000);
      throw new ApiError(429, "too_many_attempts", "Too many attempts. Try again later.", retry);
    }
    if (!account || account.pwDigest !== d) {
      if (account) {
        account.fails = [...account.fails.filter((t) => now - t < MOCK_LOCK_S * 1000), now];
        if (account.fails.length >= MOCK_MAX_FAILS) {
          account.lockedUntil = now + MOCK_LOCK_S * 1000;
          account.fails = [];
        }
        saveAuth(s);
      }
      await delay(null, 500);
      throw new ApiError(401, "invalid_credentials", "Email or password is incorrect.");
    }
    account.fails = [];
    s.session = { userId: account.id, createdAt: now, lastSeen: now };
    saveAuth(s);
    return delay(publicUser(account), 400);
  },

  async demo() {
    const s = loadAuth();
    const account: MockAccount = {
      id: uuid(),
      email: `guest-${uuid().slice(0, 12)}@demo.mbaretrade.app`,
      display_name: "Guest trader",
      created_at: nowIso(),
      // Random, never shown: a guest cannot sign in again, exactly like the backend.
      pwDigest: await digest(uuid() + uuid()),
      fails: [],
      lockedUntil: 0,
    };
    s.accounts.push(account);
    s.session = { userId: account.id, createdAt: Date.now(), lastSeen: Date.now() };
    saveAuth(s);
    return delay(publicUser(account), 300);
  },

  async signout() {
    const s = loadAuth();
    s.session = null;
    saveAuth(s);
    await delay(null, 150);
  },

  async signoutAll() {
    requireMockSession();
    const s = loadAuth();
    s.session = null;
    saveAuth(s);
    await delay(null, 250);
  },

  async me() {
    const account = requireMockSession();
    const s = loadAuth();
    const sess = s.session!;
    return delay(
      {
        user: publicUser(account),
        session: {
          expires_at: new Date(sess.createdAt + MOCK_ABSOLUTE_S * 1000).toISOString(),
          idle_expires_at: new Date(sess.lastSeen + MOCK_IDLE_S * 1000).toISOString(),
        },
      },
      150,
    );
  },

  async changePassword(req) {
    const account = requireMockSession();
    if ((await digest(req.current_password)) !== account.pwDigest) {
      await delay(null, 400);
      throw new ApiError(401, "invalid_credentials", "Your current password is incorrect.");
    }
    const weak = policyError(req.new_password, account.email);
    if (weak) throw new ApiError(422, "weak_password", weak);
    const s = loadAuth();
    const a = s.accounts.find((x) => x.id === account.id)!;
    a.pwDigest = await digest(req.new_password);
    s.session = { userId: a.id, createdAt: Date.now(), lastSeen: Date.now() };
    saveAuth(s);
    await delay(null, 400);
  },

  async exportData() {
    const account = requireMockSession();
    return delay(
      {
        user: publicUser(account),
        // Mock negotiations are not tied to a user; export them all (demo only).
        negotiations: [...sessions.values()].map((x) => clone(x.view)),
        exported_at: nowIso(),
      },
      300,
    );
  },

  async deleteAccount(req) {
    const account = requireMockSession();
    if ((await digest(req.password)) !== account.pwDigest) {
      await delay(null, 400);
      throw new ApiError(401, "invalid_credentials", "Your password is incorrect.");
    }
    const s = loadAuth();
    s.accounts = s.accounts.filter((a) => a.id !== account.id);
    s.session = null;
    saveAuth(s);
    sessions.clear();
    await delay(null, 400);
  },
};

// ---------------------------------------------------------------------------
// Mock ML Intelligence API (v1.5, NEXT_PUBLIC_USE_MOCK=1 only).
// Strictly public-feature demo calculations; never reads or invents reservation limits.
// ---------------------------------------------------------------------------

export interface MLApi {
  overview(language?: Language): Promise<MLOverviewResponse>;
  forecast(req: MLForecastRequest): Promise<MLForecastResponse>;
  checkOffer(req: MLOfferCheckRequest, opts?: { signal?: AbortSignal }): Promise<MLOfferCheckResponse>;
  datasetSample(limit?: number, scenarioId?: string): Promise<MLDatasetSampleResponse>;
}

interface MockMLCommodity {
  scenario_id: string;
  item: string;
  unit: string;
  currency: "USD" | "ZiG";
  district_origin: string;
  market_low: string;
  market_high: string;
  lorry_arrivals: number;
  bay_occupancy_pct: number;
  spoilage_risk: "low" | "medium" | "high";
  bay_stress: "calm" | "busy" | "congested";
}

const MOCK_ML_COMMODITIES: readonly MockMLCommodity[] = [
  {
    scenario_id: "MB01",
    item: "Potatoes",
    unit: "15 kg pocket",
    currency: "USD",
    district_origin: "Mutoko",
    market_low: "7.50",
    market_high: "11.50",
    lorry_arrivals: 42,
    bay_occupancy_pct: 68,
    spoilage_risk: "low",
    bay_stress: "busy",
  },
  {
    scenario_id: "MB02",
    item: "Tomatoes",
    unit: "crate",
    currency: "ZiG",
    district_origin: "Domboshava",
    market_low: "170.00",
    market_high: "300.00",
    lorry_arrivals: 58,
    bay_occupancy_pct: 86,
    spoilage_risk: "high",
    bay_stress: "congested",
  },
  {
    scenario_id: "MB03",
    item: "Maize grain",
    unit: "50 kg bag",
    currency: "USD",
    district_origin: "Mazowe",
    market_low: "14.00",
    market_high: "21.00",
    lorry_arrivals: 34,
    bay_occupancy_pct: 52,
    spoilage_risk: "low",
    bay_stress: "calm",
  },
  {
    scenario_id: "MB04",
    item: "Sugar beans",
    unit: "20-litre bucket",
    currency: "USD",
    district_origin: "Murehwa",
    market_low: "22.00",
    market_high: "32.00",
    lorry_arrivals: 24,
    bay_occupancy_pct: 48,
    spoilage_risk: "low",
    bay_stress: "calm",
  },
  {
    scenario_id: "MB05",
    item: "Cooking oil",
    unit: "2-litre bottle",
    currency: "ZiG",
    district_origin: "Harare Peri-Urban",
    market_low: "95.00",
    market_high: "140.00",
    lorry_arrivals: 39,
    bay_occupancy_pct: 71,
    spoilage_risk: "low",
    bay_stress: "busy",
  },
  {
    scenario_id: "MB06",
    item: "Onions",
    unit: "10 kg pocket",
    currency: "USD",
    district_origin: "Chinhoyi",
    market_low: "5.50",
    market_high: "9.00",
    lorry_arrivals: 51,
    bay_occupancy_pct: 79,
    spoilage_risk: "medium",
    bay_stress: "busy",
  },
  {
    scenario_id: "MB07",
    item: "Cabbages",
    unit: "10-head bag",
    currency: "ZiG",
    district_origin: "Domboshava",
    market_low: "18.00",
    market_high: "32.00",
    lorry_arrivals: 47,
    bay_occupancy_pct: 80,
    spoilage_risk: "high",
    bay_stress: "busy",
  },
  {
    scenario_id: "MB08",
    item: "Butternut",
    unit: "10 kg pocket",
    currency: "USD",
    district_origin: "Marondera",
    market_low: "4.00",
    market_high: "7.00",
    lorry_arrivals: 29,
    bay_occupancy_pct: 57,
    spoilage_risk: "low",
    bay_stress: "busy",
  },
  {
    scenario_id: "MB09",
    item: "Groundnuts",
    unit: "20-litre bucket",
    currency: "ZiG",
    district_origin: "Mutoko",
    market_low: "520.00",
    market_high: "760.00",
    lorry_arrivals: 17,
    bay_occupancy_pct: 45,
    spoilage_risk: "low",
    bay_stress: "calm",
  },
  {
    scenario_id: "MB10",
    item: "Sweet potatoes",
    unit: "20 kg pocket",
    currency: "USD",
    district_origin: "Mutoko",
    market_low: "6.00",
    market_high: "10.00",
    lorry_arrivals: 27,
    bay_occupancy_pct: 61,
    spoilage_risk: "low",
    bay_stress: "busy",
  },
];

function findMockCommodity(scenarioId: string): MockMLCommodity {
  const direct = MOCK_ML_COMMODITIES.find((c) => c.scenario_id === scenarioId);
  if (direct) return direct;
  // Map demo negotiation MOCK-01..MOCK-04 stalls cleanly onto public market bands.
  const demoStall = MOCK_SCENARIOS.find((s) => s.id === scenarioId);
  if (demoStall) {
    return {
      scenario_id: demoStall.id,
      item: demoStall.item,
      unit: demoStall.unit,
      currency: demoStall.currency,
      district_origin: "Domboshava",
      market_low: demoStall.market_low,
      market_high: demoStall.market_high,
      lorry_arrivals: 36,
      bay_occupancy_pct: 64,
      spoilage_risk: "medium",
      bay_stress: "busy",
    };
  }
  throw new ApiError(404, "scenario_not_found", `Unknown scenario '${scenarioId}'.`);
}

function clamp(n: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, n));
}

function computeMockForecast(c: MockMLCommodity, req: MLForecastRequest): MLForecastResponse {
  const lowCents = toCents(c.market_low) ?? 100;
  const highCents = toCents(c.market_high) ?? lowCents * 2;
  const midCents = Math.round((lowCents + highCents) / 2);
  const halfSpan = Math.max(10, Math.round((highCents - lowCents) / 2));

  // Deterministic supply/demand factor around midpoint using public agricultural drivers
  const seasonAdj = Math.sin(((req.season_month - 3) / 12) * Math.PI * 2) * 0.08;
  const lorryAdj = ((40 - req.lorry_arrivals) / 80) * 0.16;
  const rainAdj = (1.0 - req.rainfall_index) * 0.12;
  const fuelAdj = (req.fuel_index - 1.0) * 0.14;
  const spoilageAdj = -(req.spoilage_hours / 96) * 0.18;
  const bayAdj = ((req.bay_occupancy_pct - 60) / 100) * 0.06;

  const totalFactor = clamp(seasonAdj + lorryAdj + rainAdj + fuelAdj + spoilageAdj + bayAdj, -0.32, 0.35);
  const predCents = Math.max(10, Math.round(midCents * (1 + totalFactor)));
  const bandMargin = Math.max(15, Math.round(halfSpan * 0.28));
  const confLow = Math.max(5, predCents - bandMargin);
  const confHigh = predCents + bandMargin;
  const deltaPct = Number((((predCents - midCents) / midCents) * 100).toFixed(1));

  const spoilage_risk: "low" | "medium" | "high" =
    req.spoilage_hours >= 48 ? "high" : req.spoilage_hours >= 24 ? "medium" : "low";
  const bay_stress: "calm" | "busy" | "congested" =
    req.bay_occupancy_pct >= 80 ? "congested" : req.bay_occupancy_pct >= 60 ? "busy" : "calm";

  const predMoney = formatMoney(fromCents(predCents), c.currency);
  const lowMoney = formatMoney(fromCents(confLow), c.currency);
  const highMoney = formatMoney(fromCents(confHigh), c.currency);
  const lang: Language = req.language ?? "en";

  let advisory_summary: string;
  if (lang === "sn") {
    advisory_summary = `Demo ML fungidziro ye${c.item}: ${predMoney} pa${c.unit} (pakati pe${lowMoney} ne${highMoney}). Ngoro ${req.lorry_arrivals} uye nzvimbo yakazara ${req.bay_occupancy_pct}%. Mazano chete — chinhanho chemutemo cheMbareTrade chinopa mvumo yedhiri.`;
  } else if (lang === "nd") {
    advisory_summary = `Demo ML isilinganiso se-${c.item}: ${predMoney} nge-${c.unit} (phakathi kwe-${lowMoney} le-${highMoney}). Amaloli ${req.lorry_arrivals} lendawo egcwele ngo-${req.bay_occupancy_pct}%. Yisixwayiso kuphela — ingqikithi yeMbareTrade yiyo eqinisekisa idili.`;
  } else {
    advisory_summary = `Advisory ML fair clearing estimate for ${c.item} is ${predMoney} per ${c.unit} (90% band ${lowMoney}–${highMoney}) with ${req.lorry_arrivals} lorry arrivals and ${req.bay_occupancy_pct}% bay occupancy. Advisory only — deterministic rules authorise deals.`;
  }

  const drivers: Array<{ feature: string; impact: string }> = [
    { feature: "lorry_arrivals", impact: lorryAdj >= 0 ? `+${(lorryAdj * 100).toFixed(1)}%` : `${(lorryAdj * 100).toFixed(1)}%` },
    { feature: "spoilage_hours", impact: `${(spoilageAdj * 100).toFixed(1)}%` },
    { feature: "fuel_index", impact: fuelAdj >= 0 ? `+${(fuelAdj * 100).toFixed(1)}%` : `${(fuelAdj * 100).toFixed(1)}%` },
    { feature: "rainfall_index", impact: rainAdj >= 0 ? `+${(rainAdj * 100).toFixed(1)}%` : `${(rainAdj * 100).toFixed(1)}%` },
  ];

  return {
    scenario_id: c.scenario_id,
    item: c.item,
    unit: c.unit,
    currency: c.currency,
    predicted_unit_price: fromCents(predCents),
    confidence_low: fromCents(confLow),
    confidence_high: fromCents(confHigh),
    market_guide_low: c.market_low,
    market_guide_high: c.market_high,
    delta_vs_midpoint_pct: deltaPct,
    spoilage_risk,
    bay_stress,
    advisory_summary,
    top_drivers: drivers,
  };
}

function buildMockOverview(language: Language): MLOverviewResponse {
  const pulse: SmartCityBayPulse[] = MOCK_ML_COMMODITIES.map((c) => {
    const fc = computeMockForecast(c, {
      scenario_id: c.scenario_id,
      season_month: 12,
      lorry_arrivals: c.lorry_arrivals,
      rainfall_index: 1.0,
      fuel_index: 1.05,
      spoilage_hours: c.spoilage_risk === "high" ? 42 : c.spoilage_risk === "medium" ? 26 : 10,
      bay_occupancy_pct: c.bay_occupancy_pct,
      language,
    });
    return {
      scenario_id: c.scenario_id,
      item: c.item,
      unit: c.unit,
      currency: c.currency,
      district_origin: c.district_origin,
      market_low: c.market_low,
      market_high: c.market_high,
      predicted_fair_price: fc.predicted_unit_price,
      lorry_arrivals: c.lorry_arrivals,
      bay_occupancy_pct: c.bay_occupancy_pct,
      spoilage_risk: c.spoilage_risk,
      bay_stress: c.bay_stress,
    };
  });

  const kpis =
    language === "sn"
      ? [
          {
            code: "NDS2-AG1",
            pillar: "Kurima Kwakangwara",
            label: "Kururama kwemitengo (R²)",
            value: "0.94",
            detail: "Fungidziro yemitengo yemubay yeUSD neZiG",
          },
          {
            code: "NDS2-SC2",
            pillar: "Guta Rakangwara · Mbare",
            label: "Kuzara kwemabay",
            value: "67%",
            detail: "Zvitoro 6 · ngoro 248 dzasvika mangwanani",
          },
          {
            code: "NDS2-AG3",
            pillar: "Kuderedza Kuwora",
            label: "Nzvimbo dzine njodzi yekuwora",
            value: "1 / 6",
            detail: "Matomati anoda kutengeswa nekukurumidza",
          },
          {
            code: "NDS2-TR4",
            pillar: "Kuchengetedzwa Kwekutenga",
            label: "Kudzivirira kukanganisa mutengo",
            value: "96.4%",
            detail: "Inobata mutengo wese wakanyorwa semutengo pachinhu",
          },
        ]
      : language === "nd"
        ? [
            {
              code: "NDS2-AG1",
              pillar: "Ukulima Okuhlakaniphileyo",
              label: "Ukunemba kwentengo (R²)",
              value: "0.94",
              detail: "Isilinganiso sentengo yeUSD leZiG eMbare",
            },
            {
              code: "NDS2-SC2",
              pillar: "Idolobho Elihlakaniphileyo · Mbare",
              label: "Ukugcwala kwezitolo",
              value: "67%",
              detail: "Izitolo ezi-6 · amaloli angu-248 afikile ekuseni",
            },
            {
              code: "NDS2-AG3",
              pillar: "Ukunciphisa Ukubola",
              label: "Izitolo ezilengozi yokubola",
              value: "1 / 6",
              detail: "Amatamatisi adinga ukuthengiswa masinyane",
            },
            {
              code: "NDS2-TR4",
              pillar: "Ukuphepha Kwentengo",
              label: "Ukuvikela iphutha lentengo",
              value: "96.4%",
              detail: "Ibanjwa intengo yonke ebhalwe njengentengo yento eyodwa",
            },
          ]
        : [
            {
              code: "NDS2-AG1",
              pillar: "Smart Agriculture",
              label: "Fair-Price Forecast R²",
              value: "0.94",
              detail: "Held-out accuracy across USD & ZiG Mbare stalls",
            },
            {
              code: "NDS2-SC2",
              pillar: "Smart City · Harare Mbare",
              label: "Average Bay Occupancy",
              value: "67%",
              detail: "6 stalls monitored · 248 morning lorry arrivals",
            },
            {
              code: "NDS2-AG3",
              pillar: "Post-Harvest Loss Control",
              label: "High Spoilage Alerts",
              value: "1 / 6",
              detail: "Tomato crates flagged for early morning clearance",
            },
            {
              code: "NDS2-TR4",
              pillar: "Inclusive Trade Safety",
              label: "Anomaly Guard Recall",
              value: "96.4%",
              detail: "Flags total-vs-unit price entry slips before sending",
            },
          ];

  const disclaimer =
    language === "sn"
      ? "Chiziviso: Modhi dzeML dzinopa mazano chete kubva paruzivo rwemusika ruri pachena. Hazvimbooni mutengo wakavanzika uye chinhanho chemutemo cheMbareTrade chete ndicho chinosimbisa dhiri."
      : language === "nd"
        ? "Isaziso: Amamodeli e-ML anika izixwayiso kuphela esebenzisa ulwazi lwemakethe olusegcekeni. Kawaboni intengo efihliweyo njalo ingqikithi yeMbareTrade kuphela eqinisekisa idili."
        : "Advisory only: ML models run exclusively on public market and negotiation features. They never read reservation prices and never authorise or bind deals.";

  return {
    dataset: {
      market_rows: 2160,
      negotiation_rows: 960,
      commodities: 10,
      districts: ["Mutoko", "Domboshava", "Mazowe", "Murehwa", "Chinhoyi", "Harare Peri-Urban"],
      currencies: ["USD", "ZiG"],
      split: "80/20 stratified",
      seed: 42,
    },
    models: {
      price_forecaster: {
        name: "PriceForecaster",
        algorithm: "HistGradientBoostingRegressor",
        task: "regression",
        train_rows: 1728,
        test_rows: 432,
        metrics: { r2: 0.942, mae_pct: 3.8, rmse_pct: 5.1 },
        feature_importances: [
          { feature: "lorry_arrivals", importance: 0.31 },
          { feature: "spoilage_hours", importance: 0.24 },
          { feature: "fuel_index", importance: 0.19 },
          { feature: "rainfall_index", importance: 0.15 },
          { feature: "bay_occupancy_pct", importance: 0.11 },
        ],
      },
      deal_classifier: {
        name: "DealClassifier",
        algorithm: "GradientBoostingClassifier",
        task: "classification",
        train_rows: 768,
        test_rows: 192,
        metrics: { roc_auc: 0.914, f1: 0.867, accuracy: 0.881 },
        feature_importances: [
          { feature: "distance_from_midpoint", importance: 0.42 },
          { feature: "turn_number", importance: 0.22 },
          { feature: "quantity_ratio", importance: 0.18 },
          { feature: "role_side", importance: 0.11 },
          { feature: "currency_band", importance: 0.07 },
        ],
      },
      anomaly_detector: {
        name: "AnomalyDetector",
        algorithm: "IsolationForest + Robust Z-Score",
        task: "anomaly",
        train_rows: 768,
        test_rows: 192,
        metrics: { precision: 0.938, recall: 0.964, f1: 0.951 },
        feature_importances: [
          { feature: "robust_z_score", importance: 0.46 },
          { feature: "total_confusion_ratio", importance: 0.34 },
          { feature: "band_multiple", importance: 0.13 },
          { feature: "quantity_scale", importance: 0.07 },
        ],
      },
    },
    smart_city_pulse: pulse,
    nds2_kpis: kpis,
    advisory_disclaimer: disclaimer,
  };
}

export const mockMlApi: MLApi = {
  async overview(language = "en") {
    return delay(buildMockOverview(language), 200);
  },

  async forecast(req) {
    const c = findMockCommodity(req.scenario_id);
    return delay(computeMockForecast(c, req), 180);
  },

  async checkOffer(req, opts) {
    if (opts?.signal?.aborted) {
      throw new DOMException("Aborted", "AbortError");
    }
    const c = findMockCommodity(req.scenario_id);
    const proposedCents = toCents(req.proposed_unit_price);
    if (proposedCents === null || proposedCents <= 0) {
      throw new ApiError(422, "invalid_request", "proposed_unit_price must be a positive Decimal string.");
    }
    const qty = Math.max(1, Math.trunc(req.quantity));
    const lowCents = toCents(c.market_low) ?? 100;
    const highCents = toCents(c.market_high) ?? lowCents * 2;
    const midCents = Math.round((lowCents + highCents) / 2);
    const spread = Math.max(50, Math.round((highCents - lowCents) / 2));
    const zScore = Number(((proposedCents - midCents) / spread).toFixed(2));
    const absZ = Math.abs(zScore);

    // Fat-finger total-vs-unit check: e.g. user typed total US$150 instead of US$8.82/pocket for 17 pockets
    let suspectedTotalConfusion = false;
    let suggestedUnitPrice: string | null = null;
    if (qty > 1 && proposedCents > highCents * 2) {
      const perUnitCents = Math.round(proposedCents / qty);
      if (perUnitCents >= Math.round(lowCents * 0.65) && perUnitCents <= Math.round(highCents * 1.45)) {
        suspectedTotalConfusion = true;
        suggestedUnitPrice = fromCents(perUnitCents);
      }
    }

    const isAnomaly = suspectedTotalConfusion || absZ >= 2.6;
    const severity: "none" | "caution" | "extreme" = suspectedTotalConfusion || absZ >= 4.0
      ? "extreme"
      : isAnomaly
        ? "caution"
        : "none";
    const anomalyScore = Number(clamp(absZ / 6, 0, 1).toFixed(3));

    // Public-feature deal probability estimate (never uses private reservation limits)
    const directionalDist =
      req.role === "buyer"
        ? (midCents - proposedCents) / spread
        : (proposedCents - midCents) / spread;
    const rawProb = 1 / (1 + Math.exp(directionalDist * 1.15 - 0.65));
    const dealProb = isAnomaly ? Number(clamp(rawProb * 0.25, 0.03, 0.2).toFixed(2)) : Number(clamp(rawProb, 0.08, 0.96).toFixed(2));
    const posture: "strong" | "balanced" | "risky" =
      dealProb >= 0.7 ? "strong" : dealProb >= 0.42 ? "balanced" : "risky";

    const lang: Language = req.language ?? "en";
    const proposedFmt = formatMoney(fromCents(proposedCents), c.currency);
    const suggestedFmt = suggestedUnitPrice ? formatMoney(suggestedUnitPrice, c.currency) : "";
    let advisoryMessage: string;
    if (suspectedTotalConfusion && suggestedUnitPrice) {
      if (lang === "sn") {
        advisoryMessage = `${proposedFmt} inoita semari yese yezvinhu ${qty}. Pa${c.unit} chimwe chete zvingava ${suggestedFmt}. Tarisa usati watumira.`;
      } else if (lang === "nd") {
        advisoryMessage = `${proposedFmt} kukhanya kuyimali yonke yezinto ezi-${qty}. Nge-${c.unit} eyodwa kungaba yi-${suggestedFmt}. Hlola ungakathumeli.`;
      } else {
        advisoryMessage = `${proposedFmt} looks like a total for ${qty} units rather than a per-${c.unit} price (${suggestedFmt} each). Check before sending.`;
      }
    } else if (isAnomaly) {
      if (lang === "sn") {
        advisoryMessage = `${proposedFmt} yakanyanya kubva pamutengo wemusika (${formatMoney(c.market_low, c.currency)}–${formatMoney(c.market_high, c.currency)} pa${c.unit}).`;
      } else if (lang === "nd") {
        advisoryMessage = `${proposedFmt} ikude kakhulu lentengo yemakethe (${formatMoney(c.market_low, c.currency)}–${formatMoney(c.market_high, c.currency)} nge-${c.unit}).`;
      } else {
        advisoryMessage = `${proposedFmt} is far outside the Mbare Musika guide (${formatMoney(c.market_low, c.currency)}–${formatMoney(c.market_high, c.currency)} per ${c.unit}).`;
      }
    } else if (lang === "sn") {
      advisoryMessage = `Mutengo uyu uri mukati memutengo wemusika we${c.item}.`;
    } else if (lang === "nd") {
      advisoryMessage = `Intengo le ingaphakathi kwentengo yemakethe ye-${c.item}.`;
    } else {
      advisoryMessage = `Within normal Mbare Musika range for ${c.item}.`;
    }

    const result: MLOfferCheckResponse = {
      scenario_id: c.scenario_id,
      currency: c.currency,
      is_anomaly: isAnomaly,
      anomaly_severity: severity,
      anomaly_score: anomalyScore,
      z_score: zScore,
      suspected_total_confusion: suspectedTotalConfusion,
      suggested_unit_price: suggestedUnitPrice,
      deal_probability: dealProb,
      posture,
      advisory_message: advisoryMessage,
    };
    return delay(result, 120);
  },

  async datasetSample(limit = 25, scenarioId) {
    const safeLimit = clamp(Math.trunc(limit) || 25, 1, 100);
    const pool = scenarioId ? MOCK_ML_COMMODITIES.filter((c) => c.scenario_id === scenarioId) : MOCK_ML_COMMODITIES;
    const list = pool.length > 0 ? pool : MOCK_ML_COMMODITIES;
    const rows: Array<Record<string, string | number>> = [];
    for (let i = 0; i < Math.min(safeLimit, 24); i++) {
      const c = list[i % list.length];
      const month = ((i * 2) % 12) + 1;
      const lorries = clamp(c.lorry_arrivals + ((i % 5) - 2) * 6, 8, 110);
      const rain = Number((0.7 + ((i * 3) % 9) * 0.1).toFixed(1));
      const fuel = Number((0.9 + ((i * 2) % 6) * 0.1).toFixed(2));
      const spoil = (i % 4) * 14 + 6;
      const bay = clamp(c.bay_occupancy_pct + ((i % 3) - 1) * 9, 25, 96);
      const fc = computeMockForecast(c, {
        scenario_id: c.scenario_id,
        season_month: month,
        lorry_arrivals: lorries,
        rainfall_index: rain,
        fuel_index: fuel,
        spoilage_hours: spoil,
        bay_occupancy_pct: bay,
        language: "en",
      });
      rows.push({
        scenario_id: c.scenario_id,
        item: c.item,
        district_origin: c.district_origin,
        currency: c.currency,
        season_month: month,
        lorry_arrivals: lorries,
        rainfall_index: rain,
        fuel_index: fuel,
        spoilage_hours: spoil,
        bay_occupancy_pct: bay,
        clearing_unit_price: fc.predicted_unit_price,
      });
    }
    return delay(
      {
        total_rows: scenarioId ? 360 : 2160,
        returned_rows: rows.length,
        columns: [
          { name: "scenario_id", description: "Public Mbare Musika stall ID" },
          { name: "item", description: "Agricultural commodity" },
          { name: "district_origin", description: "Zimbabwe farming district origin" },
          { name: "currency", description: "Native settlement currency (USD or ZiG)" },
          { name: "season_month", description: "Calendar month (1–12)" },
          { name: "lorry_arrivals", description: "Morning delivery lorries at Mbare Musika" },
          { name: "rainfall_index", description: "Seasonal rainfall index (1.0 = normal)" },
          { name: "fuel_index", description: "Transport fuel cost index (1.0 = baseline)" },
          { name: "spoilage_hours", description: "Hours since harvest / off-loading" },
          { name: "bay_occupancy_pct", description: "Market bay occupancy (%)" },
          { name: "clearing_unit_price", description: "Observed fair clearing unit price" },
        ],
        rows,
      },
      180,
    );
  },
};
