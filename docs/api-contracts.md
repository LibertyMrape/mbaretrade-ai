# API contracts (v1)

Status: **approved for parallel frontend work** (2026-12-07). Backend owner: Backend & Domain. Consumer: Frontend.

Base URL: `http://localhost:8000` (frontend env `NEXT_PUBLIC_API_BASE`). JSON only. CORS allows `http://localhost:3000`.

## Rules every consumer must follow
- **Money is a string** with exactly 2 dp (`"12.50"`). Never parse it to a JS float for comparison or arithmetic. Display it as-is.
- The API **never** returns the agent's reservation price, `max_qty`, `story` or the brief `kind`. The UI must not try to show or derive them.
- A deal is shown as agreed **only** when `status === "agreed"` and `agreement` is non-null. Never infer it from message text.
- The person using the UI plays the **opponent**. MbareTrade AI is the `agent`.

## Types
```ts
type Currency = "USD" | "ZiG";
type Role = "buyer" | "seller";                     // the AGENT's role
type Status = "active" | "agreed" | "ended_no_deal";
type ActionType = "ACCEPT" | "COUNTEROFFER" | "REJECT" | "REQUEST_CLARIFICATION";

interface Terms {
  unit_price: string;   // "12.50", per unit
  currency: Currency;
  quantity: number;     // whole units
  unit: string;         // e.g. "15 kg pocket"
  total: string;        // unit_price * quantity, "200.00"
}

interface ScenarioPublic {
  id: string;            // "MB01"
  item: string;          // "Potatoes"
  unit: string;
  currency: Currency;
  market_low: string;
  market_high: string;
  market_guide: string;  // human-readable market note
}

interface TranscriptEntry {
  message_id: string;
  speaker: "agent" | "opponent";
  text: string;
  action: ActionType | null;  // agent entries only
  terms: Terms | null;        // agent: proposed/accepted terms; opponent: terms the agent understood
  at: string;                 // ISO-8601 UTC
}

interface SessionView {
  session_id: string;
  scenario: ScenarioPublic;
  agent_role: Role;
  status: Status;
  turn: number;
  transcript: TranscriptEntry[];
  current_offers: { agent: Terms | null; opponent: Terms | null };
  agreement: Terms | null;    // non-null only when status === "agreed"
  mode: "mock" | "live";      // which language engine is in use
}
```

## Endpoints
| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/api/health` | â€“ | `{ "ok": true, "mode": "mock" \| "live" }` |
| GET | `/api/scenarios` | â€“ | `ScenarioPublic[]` |
| POST | `/api/sessions` | `{ scenario_id: string, agent_role: Role, agent_opens: boolean }` | `201 SessionView` (contains the agent's opening message if `agent_opens`) |
| GET | `/api/sessions/{session_id}` | â€“ | `SessionView` |
| POST | `/api/sessions/{session_id}/messages` | `{ message_id: string (client UUID), text: string (1..2000 chars) }` | `SessionView` with the opponent entry and the agent's reply appended |

| POST | `/api/assist` | `AssistRequest` | `AssistResponse` |

### Help assistant (`/api/assist`), added 2026-12-07
A separate helper for people who get lost. It explains the app, the market terms and where the user's negotiation stands. It is **not** part of the negotiation:
- it never sends messages into a session;
- it never accepts or binds anything;
- it never sees anything the user cannot see.
```ts
interface AssistTurn { role: "user" | "assistant"; text: string }   // text 1..1000 chars
interface AssistRequest {
  question: string;              // 1..500 chars (typed or voice-transcribed)
  session_id?: string | null;    // the user's open negotiation, if any
  history?: AssistTurn[];        // last <= 6 helper turns, client-held
}
interface AssistResponse {
  answer: string;                // plain text, <= 1200 chars, safe to display
  suggestions: string[];         // 0..3 short follow-up questions
  // Optional draft for the negotiation composer, e.g. a counter-offer message. The client only
  // pre-fills the composer; the user must press Send. Never "I accept" text.
  draft_message: string | null;
  mode: "mock" | "live";
}
```
- **Context.** The helper sees only the public `SessionView` (or the scenario list when there is no session) plus a static app guide. It never sees the reservation price, brief story or brief kind, and it says so if asked.
- **Errors.** Same body as below:
  - 404 `session_not_found`;
  - 413 `message_too_long` (question over 500 characters);
  - 422 `invalid_request`;
  - 503 `engine_unavailable`.
  A live LLM failure falls back to a rule-based answer, not to a 503.

**Idempotency:** resending the same `message_id` returns the current `SessionView` unchanged, with no second reply. The client should generate one UUID per send and reuse it on retry.

## Errors
Body: `{ "error": string_code, "detail": string }`. Detail text is safe to display.

| Status | `error` | When |
|---|---|---|
| 404 | `session_not_found` / `scenario_not_found` | unknown id |
| 409 | `session_closed` | message sent after `agreed` / `ended_no_deal` |
| 413 | `message_too_long` | text > 2000 chars |
| 422 | `invalid_request` | schema validation failure |
| 429 | `too_many_sessions` | in-memory session cap reached |
| 503 | `engine_unavailable` | unexpected failure; safe to retry with the same `message_id` |

## Authentication (v1.1), added 2026-12-08. Status: approved for parallel work

ADR-0007 holds the rationale. Every endpoint **except** `GET /api/health` and the `/api/auth/signup|signin` routes requires a signed-in user. Without one the API returns `401 unauthenticated`.

### Transport rules
- **Session cookie:** `mbt_session`.
  - Attributes: `HttpOnly; SameSite=Strict; Path=/api; Secure` (`Secure` can be turned off only by `AUTH_COOKIE_SECURE=0`, for plain-http non-localhost dev).
  - Value: an opaque 256-bit random token. The server stores only its SHA-256 hash.
  - The browser never reads the cookie. The frontend calls every endpoint with `fetch(..., { credentials: "include" })`.
- **CORS:** `allow_credentials=true`, explicit origins only (`CORS_ORIGINS`), never `*`.
- **CSRF:** every `POST`/`PUT`/`DELETE` must send the header `X-MBT-CSRF: 1`. With `SameSite=Strict`, any cross-origin attempt therefore needs a CORS preflight, which is refused.
  - If the `Origin` header is present it must be in `CORS_ORIGINS`.
  - A failed check returns `403 csrf_failed`.
- **Session lifetime:**
  - Idle timeout: 15 min (`AUTH_IDLE_TIMEOUT_S`). Every authenticated request slides it.
  - Absolute lifetime: 8 h (`AUTH_ABSOLUTE_TIMEOUT_S`).
  - When either expires the response is `401 session_expired`.
- **Rotation:** sign-in and password change always issue a new token (prevents session fixation).

### Endpoints
| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/api/auth/signup` | `{ email, display_name, password }` | `201 { user: User }`, sets the cookie. `403 signup_disabled` if `AUTH_ALLOW_SIGNUP=0` |
| POST | `/api/auth/signin` | `{ email, password }` | `200 { user: User }`, sets the cookie |
| POST | `/api/auth/signout` | â€“ | `204`, revokes the session server-side and clears the cookie (also succeeds when already signed out) |
| POST | `/api/auth/signout-all` | â€“ | `204`, revokes every session of this user |
| GET | `/api/auth/me` | â€“ | `200 { user: User, session: { expires_at: string (ISO), idle_expires_at: string (ISO) } }` |
| POST | `/api/auth/password` | `{ current_password, new_password }` | `204`, rotates the current session and revokes all the user's other sessions |

```ts
type User = { id: string; email: string; display_name: string; created_at: string /* ISO */ };
```

### Rules
- **Email:** trimmed and lower-cased; at most 254 characters; basic `local@domain.tld` shape.
- **Display name:** 1â€“60 characters, no control characters.
- **Password policy (NIST SP 800-63B):**
  - 12â€“128 characters.
  - Rejected if it appears on a common-password list, equals the email, or contains the local part of the email.
  - No composition rules. Never truncated. Unicode is NFKC-normalised.
  - A failure returns `422 weak_password`; `detail` says why.
- **Hashing:** `hashlib.scrypt` with N=2^15, r=8, p=3, a 16-byte salt and a 32-byte key, versioned as `scrypt$N$r$p$salt$hash`. The comparison is constant-time.
- **Sign-in failures:**
  - Always `401 invalid_credentials` ("Email or password is incorrect.").
  - Unknown emails cost the same time (a dummy hash is checked).
- **Throttling:**
  - After 5 failures per account within 15 min, sign-in for that account returns `429 too_many_attempts` for 15 min, even with the right password.
  - The response carries a `Retry-After` header.
  - Per client IP: 20 failed attempts per 15 min.
- **Existing account on sign-up:**
  - Returns `409 email_taken`. This is an accepted enumeration trade-off for a demo without email verification; see ADR-0007.
  - Sign-up is rate-limited per IP at 10 per hour.
- **Negotiation sessions belong to the user who created them.**
  - Another user's `session_id` returns `404 session_not_found`, never 403.
  - `/api/assist` with a `session_id` follows the same rule.
- **Audit log** (logger `mbaretrade.audit`, JSON lines):
  - Events: `signup`, `signin_ok`, `signin_fail`, `signin_locked`, `signout`, `signout_all`, `password_changed`, `session_expired`.
  - Fields: timestamp, event, user_id (or a SHA-256 prefix of the email when the user is unknown), and client IP.
  - Never logged: passwords, tokens, cookie values or full emails on failures.
- **Security headers** on every API response: `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`.
- **Mock mode:** the frontend's in-browser mock may emulate auth **only** when `NEXT_PUBLIC_USE_MOCK=1`, and shows a visible "demo mode â€“ not secure" badge. The automatic "offline mock" fallback is **removed**. With the backend unreachable, the sign-in page shows "Service unavailable".

### Errors added
| Status | `error` | When |
|---|---|---|
| 401 | `unauthenticated` | no cookie, unknown or revoked token |
| 401 | `session_expired` | idle or absolute timeout |
| 401 | `invalid_credentials` | bad email/password at sign-in or a wrong `current_password` |
| 403 | `csrf_failed` | missing `X-MBT-CSRF` or bad `Origin` |
| 403 | `signup_disabled` | `AUTH_ALLOW_SIGNUP=0` |
| 409 | `email_taken` | sign-up with an existing email |
| 422 | `weak_password` | policy failure |
| 429 | `too_many_attempts` | throttled; see `Retry-After` |

### Amendment v1.2 (2026-12-08, from NFR audit)
| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/api/auth/export` | â€“ | `200` JSON download (`Content-Disposition: attachment`): `{ user, negotiations: SessionView[] owned by the user, exported_at }`. Never includes the password hash, tokens or reservation prices |
| POST | `/api/auth/delete-account` | `{ password }` | `204`. Deletes the user, revokes all sessions, drops the user's negotiation sessions, clears the cookie. Wrong password returns `401 invalid_credentials`. Audit event `account_deleted` |

Further rules:
- **Request body cap:** 64 KiB, enforced **before** JSON parsing. Larger bodies get `413 payload_too_large`.
- **Per-user quota:** at most 5 active negotiation sessions per user. Beyond that, `429 too_many_sessions`. One user can no longer exhaust the global cap.
- **Restricted endpoints:**
  - `/api/metrics` requires authentication.
  - `/api/docs` and `/api/openapi.json` are served only when `API_DOCS_ENABLED=1`. The default is off.
- **Audit email identifier:** `HMAC-SHA256(AUTH_AUDIT_PEPPER, email)[:16]`, not bare SHA-256. The pepper comes from env; if it is unset, a random per-process pepper is generated and a warning logged.
- **Correlation ID:** every response carries `X-Request-ID`. An incoming header is reused if it matches `^[A-Za-z0-9-]{8,64}$`; otherwise a fresh one is generated. It is included in every audit line.

### Decisions on backend deviations (2026-12-08)
1. `POST /api/auth/signout` is public: it succeeds without a session, as v1.1 requires. It still requires CSRF. **Accepted.**
2. The rule "password must not contain the email local part" applies only when the local part is at least 3 characters. **Accepted:** without this, a short address such as `a@x.io` would forbid every password containing the letter "a".
3. Display names also reject Unicode format/bidi characters. **Accepted.**
4. Raw password input over 1,024 characters returns `422 invalid_request`, which bounds hashing CPU. Inputs of 129–1,024 characters return `weak_password`. **Accepted.**
5. Client IP is the direct peer only. **Accepted for now.** Trusted-proxy support is a prerequisite for deployment (NFR backlog).

### Amendment v1.3 (2026-12-08, NFR hardening)
- **Per-user API rate limiting:** `POST /api/sessions`, `POST /api/sessions/{session_id}/messages`, and `POST /api/assist` enforce a per-user sliding-window limit (configurable via `RATE_LIMIT_SESSIONS_PER_MIN`, `RATE_LIMIT_MESSAGES_PER_MIN`, `RATE_LIMIT_ASSIST_PER_MIN`, bounded `1..100000`). Exceeding the limit returns `429 rate_limited` with `{ "error": "rate_limited", "detail": "Too many requests; try again later." }` and a `Retry-After` header.
- **Durable deal audit trail:** every terminal negotiation transition (`agreed` or `ended_no_deal`) is persisted once (idempotent on `session_id`) in SQLite (`deal_audit`) and emitted on `mbaretrade.audit` as `deal_agreed` or `deal_ended` with public fields only (`session_id`, `scenario_id`, `agent_role`, `status`, `turn`, and agreed `unit_price`, `quantity`, `currency`, `total_price` — never reservation prices or opponent text). Account deletion sets `deal_audit.user_id = NULL` while preserving the commercial audit record.
- **Access-control failure auditing (ASVS 7.2.2):** `mbaretrade.audit` records `csrf_failed` (403), `access_denied` (401 unauthenticated or 404 session lookup failure, never logging `session_id`), and `rate_limited` (429), rate-limited per `(event, key)` to prevent log flooding.
- **LLM metrics (`/api/metrics`):** each purpose summary also reports `model_mismatches` (count of calls where the served model differed from the pinned `LLM_MODEL`, ADR-0006).

### Amendment v1.4 (2026-12-08, Trilingual support: `en`, `sn`, `nd`)
Adds deterministic-first trilingual support for **English (`en`)**, **chiShona (`sn`)**, and **isiNdebele (`nd`)** while keeping all v1.0–v1.3 contracts and trading invariants unchanged.

```ts
type Language = "en" | "sn" | "nd"; // "en" = English, "sn" = chiShona, "nd" = isiNdebele
```

- **Optional `language` field (backwards-compatible):** `POST /api/sessions` (`CreateSession`), `POST /api/sessions/{session_id}/messages` (`SendMessage`), and `POST /api/assist` (`AssistRequest`) accept an optional `language?: Language` field defaulting to `"en"`. Any other value returns `422 invalid_request` (`invalid fields: language`).
- **Unchanged response shapes:** `SessionView` and `AssistResponse` keep their exact v1 fields so existing clients remain compatible.
- **Behaviour:**
  - Negotiation replies (opening, counter-offers, clarifications, confirmations, acceptances, and walk-aways) are rendered in the requested language while preserving exact `Decimal` amounts, currency codes, quantities, and unit strings.
  - The Help Assistant (`/api/assist`) returns answers, suggestions, refusals, and counter-offer drafts in the requested language, enforcing the same secret-protection, injection, and on-my-behalf guards deterministically across `en`, `sn`, and `nd`.
  - All trading, Decimal, currency-separation, binding (`status === "agreed"` only), and reservation-price secrecy invariants apply identically in every language.

### Amendment v1.5 (2026-12-08, ML Processing, Smart Agriculture & Smart City Intelligence — ADR-0008)
All `/api/ml/*` endpoints require authentication (`auth_gate`), enforce `X-MBT-CSRF: 1` on `POST`, enforce per-user rate limiting, and operate strictly on **public** market & negotiation features (never reading `ReservationPrice` or altering binding decisions).

| Method | Path | Body / Query | Response |
|---|---|---|---|
| GET | `/api/ml/overview` | `?language=en\|sn\|nd` | `200 MLOverviewResponse`: dataset stats, trained model evaluation metrics (`price_forecaster`, `deal_classifier`, `anomaly_detector`), feature importances, Harare Mbare Musika Smart City bay pulse, and NDS2 KPI cards |
| POST | `/api/ml/forecast` | `MLForecastRequest` | `200 MLForecastResponse`: ML fair clearing price (`Decimal` 2-dp string in commodity's native currency), confidence band `[low, high]`, market guide comparison, spoilage risk, bay stress, top drivers, and trilingual advisory summary |
| POST | `/api/ml/check-offer` | `MLOfferCheckRequest` | `200 MLOfferCheckResponse`: anomaly flag & severity (`none\|caution\|extreme`), z-score, `suspected_total_confusion` + `suggested_unit_price` (catches total-vs-unit fat-finger errors), real-time ML `deal_probability` (`0..1`), posture (`strong\|balanced\|risky`), and trilingual advisory message |
| GET | `/api/ml/dataset/sample` | `?limit=25&scenario_id=...` | `200 MLDatasetSampleResponse`: paginated sample of the Mbare Musika market dataset (`limit` bounded `1..100`) with schema metadata |

```ts
type MLForecastRequest = {
  scenario_id: string;
  season_month: number;      // 1..12
  lorry_arrivals: number;    // 1..120
  rainfall_index: number;    // 0.0..2.0 (1.0 = normal)
  fuel_index: number;        // 0.5..2.5 (1.0 = baseline)
  spoilage_hours: number;    // 0..120
  bay_occupancy_pct: number; // 0..100
  language?: Language;       // default "en"
};

type MLOfferCheckRequest = {
  scenario_id: string;
  proposed_unit_price: string; // Decimal string (> 0)
  quantity: number;            // 1..10000
  role: "buyer" | "seller";    // the human user's side
  turn_number?: number;        // 0..50, default 1
  language?: Language;         // default "en"
};
```

- Unknown `scenario_id` returns `404 scenario_not_found`.
- Out-of-range inputs or invalid `language` return `422 invalid_request`.
- Exceeding per-user ML rate limit returns `429 rate_limited` with `Retry-After`.


### Amendment "Market, logistics & SMS" (2026-12-08, Backend, proposed; ADR `0008-advisory-ml-price-band.md` is Proposed)
Real WFP Zimbabwe prices via `app.market.service`. Separate from v1.5 `/api/ml/*`, and does not depend on it.

**Common rules**
- **Auth and CSRF.**
  - Every route needs a signed-in user. Without one: `401 unauthenticated`.
  - Every `POST` needs `X-MBT-CSRF: 1`. Without it: `403 csrf_failed`.
- **Rate limit.** One per-user bucket for all five routes, limited by `RATE_LIMIT_ML_PER_MIN` (default 120 per minute). Over the limit: `429 rate_limited` with a `Retry-After` header.
- **Money.** A 2 dp string, in the series' own currency. There is no conversion.
- **Labels.** `basis` is `"observed"` for WFP observations and `"modelled"` for bands and the congestion proxy. Show the label and the `provenance` next to the value.
- **Errors.**
  - Body: `{ error, detail }`. `detail` is a fixed string and never echoes input.
  - New codes:
    - `404 series_not_found`;
    - `422 forecast_unavailable`;
    - `503 market_unavailable` (model artifact not built);
    - `422 invalid_request` (bad, missing or out-of-range field, e.g. `detail: "invalid fields: on"`).
- **Names.** Commodity and market names are matched case-insensitively against the catalogue. Responses return the canonical names. WFP spells the market `"Mbare"`.

| Method | Path | Query / Body | Response |
|---|---|---|---|
| GET | `/api/market/commodities` | – | `{ basis: "observed", provenance, items: SeriesInfo[] }` |
| GET | `/api/market/prices` | `commodity`, `market`, `currency` (`USD`\|`ZiG`), all required | `SeriesInfo & { basis: "observed", provenance, observations: { observed_on: "YYYY-MM-DD", price: string }[] }` (at most 240, oldest first) |
| GET | `/api/market/forecast` | same as `/prices`, plus optional `on=YYYY-MM-DD` (default today; up to 366 days ahead) | `Band & { anchor_observed_on: string\|null, anchor_age_days: number\|null, stale: boolean, disclaimer }` |
| POST | `/api/logistics/recommend` | `LogisticsRequest` | `LogisticsResponse` |
| POST | `/api/sms/simulate` | `{ text: string (<=1000 chars) }` | `{ reply: string (<=160 chars), chars: number, simulated: true }`. Nothing is sent. |

```ts
interface SeriesInfo { commodity: string; market: string; unit: string; currency: "USD" | "ZiG" }
interface Band extends SeriesInfo {
  on: string; low: string; mid: string; high: string; coverage: string;   // "0.80"
  model_version: string; provenance: string; basis: "modelled";
}
interface LogisticsRequest {
  commodity: string;            // 1..80 chars: letters, digits, space ( ) - , . / '
  day: string;                  // YYYY-MM-DD, yesterday .. +366 days
  market?: string;              // default "Mbare"
  currency?: "USD" | "ZiG";     // if set and the series exists, adds price_band
  top_n?: number;               // 1..24, default 3
}
interface Slot {
  start: "HH:MM"; end: "HH:MM";
  congestion_index: string;     // "0.00".."1.00", modelled proxy, NOT measured
  score: string;                // lower is better
  perishability: "high" | "medium" | "low" | "none";
  reasons: string[];            // display as-is
  basis: "modelled";
}
interface LogisticsResponse {
  basis: "modelled"; profile_version: string; assumptions: string[];  // show the assumptions
  day: string; weekday: string; perishability: string;
  slots: Slot[];                // best first
  price_band: (Band & { anchor_observed_on: string | null; note: string }) | null;
  disclaimer: string;
}
```

**Data freshness.**
- A band is anchored on the series' last observation, and some WFP series are old: Mbare USD ends in 2017-07.
- When `stale` is true, or `anchor_observed_on` is old, the UI must say so.
- The planner's `note` flags data older than 45 days instead of quoting it.

**SMS grammar.**
- Form: `PRICE <crop> [<market>] <USD|ZIG>`, for example `PRICE MAIZE HARARE USD`. `HARARE` and `MUSIKA` are read as `Mbare`.
- `HELP` (or any other text) returns the fixed help reply.
- An ambiguous crop gets "Be more specific: …". A crop sold in several markets gets "Add a market: …".
- Input over 160 characters, or containing characters outside letters, digits and `( ) - . , / '`, gets a fixed reply. The input is never reflected.
