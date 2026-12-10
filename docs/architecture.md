# MbareTrade AI — System Architecture

- **Status:** v2.0 (M1–M8 + Trilingual + Voice-over-Text + Advisory ML Smart Agriculture & Smart City)
- **Updated:** 2026-12-08
- **Related Documents:** `docs/decisions/0001`–`0008`, `docs/api-contracts.md` (v1.5), `docs/non-functional-requirements.md`, `docs/threat-model.md`, `docs/capstone-nds2-commercialisation.md`.

---

## 1. Architectural Principles

1. **The LLM and ML layers advise; the deterministic core authorises (ADR-0001, ADR-0008).** Language understanding, natural phrasing, and market/offer ML analytics are probabilistic and strictly non-binding. Pricing boundaries, `Decimal` arithmetic, offer validation, state transitions, and deal commitment are enforced exclusively in plain Python domain code.
2. **Structural secret isolation (ADR-0001).** Neither the LLM (`services/llm/`, `services/nlu/`, `services/dialogue/`, `services/assist/`) nor the ML layer (`services/ml/`) ever receives `ReservationPrice`. They operate strictly on public brief/market fields and already-chosen offer terms. A model cannot leak a limit it never sees.
3. **Exact monetary precision & currency isolation (ADR-0002, ADR-0003).** Binding money uses Python `Decimal` (at most 2 decimal places, floats rejected, finer precision rejected rather than rounded). `USD` and `ZiG` are never mixed or converted in a binding decision or ML commodity forecast.
4. **Explicit free-text binding semantics (ADR-0005).** Polite assent ("ok", "sure"), inferred currency/quantity, total-price quotes, and third-party anchors never auto-bind; deals bind only via `NegotiationState.accept_opponent_offer` or `record_opponent_acceptance` after full policy validation.
5. **Fail-closed fintech security (ADR-0007).** Every API route except explicit health and auth entrypoints requires a verified server-side session behind an opaque `HttpOnly; Secure; SameSite=Strict` cookie (`mbt_session`), CSRF header + Origin verification, per-user ownership, quotas, and rate limiting.

---

## 2. Layered System Overview

```text
+----------------------------------------------------------------------------------+
| FRONTEND: Next.js 16.5 / React 19 / TypeScript (strict) — frontend/              |
|  - App Router: / (workspace), /intelligence (Smart Agri/City), /account,         |
|    /signin, /signup, /privacy, /terms, /maintenance (outage countdown)           |
|  - Trilingual i18n (EN / SN / ND) + Two-Way Voice-over-Text (Web Speech STT/TTS) |
|  - Simple/Detailed Workspace, Confirm-Before-Binding Dialog, Guide Sheet         |
|  - 1080x1360 PNG Deal Receipt Renderer (SVG -> Canvas, public fields only)       |
+----------------------------------------+-----------------------------------------+
                                         | HTTPS (Cookie + X-MBT-CSRF: 1 + X-Request-ID)
                                         v
+----------------------------------------------------------------------------------+
| API & AUTH LAYER: FastAPI v1.5 — backend/app/api/ & backend/app/auth/            |
|  - Middleware (outer -> inner): SecurityHeaders -> CORS -> BodySizeLimit (64KiB) |
|  - App-wide auth_gate (fail-closed) + SlidingWindowLimiter (per-user 429)        |
|  - SQLite Store (data/mbaretrade.db): users, auth_sessions, login_attempts,      |
|    deal_audit (durable public commercial audit trail)                            |
|  - In-memory SessionStore (per-session threading.Lock, per-user quota <= 5)      |
+--------------------+------------------------------------------+------------------+
                     |                                          |
                     v                                          v
+--------------------------------------------+  +----------------------------------+
| DIALOGUE, NLU, GUIDE & LLM LAYER           |  | ML PROCESSING LAYER (ADR-0008)   |
| backend/app/services/{nlu,dialogue,assist, |  | backend/app/services/ml/         |
|                       llm}/                |  | (STRICTLY ADVISORY — PUBLIC ONLY)|
|  - NLU: rules.py + llm_extractor.py        |  |  - data/*.csv (2,400 market +    |
|    (fallback to deterministic rules)       |  |    1,200 negotiation rows)       |
|  - Dialogue: NegotiationAgent + trilingual |  |  - PriceForecaster               |
|    phrasing (en, sn, nd) + validator       |  |    (GradientBoostingRegressor)   |
|  - Guide: AssistService (read-only public  |  |  - DealClassifier                |
|    SessionView, secret-guarded, en/sn/nd)  |  |    (GradientBoostingClassifier)  |
|  - LLM: SecretGuardedProvider -> LLM provider    |  |  - AnomalyDetector               |
|    OpenAI-compatible adapter (pinned model |  |    (IsolationForest + z-score +  |
|    ADR-0006) or deterministic MockProvider |  |     Total-vs-Unit Fat-Finger)    |
+--------------------+-----------------------+  +----------------------------------+
                     |
                     | Validated Structured Terms Only
                     v
+----------------------------------------------------------------------------------+
| DETERMINISTIC TRADING, STRATEGY & POLICY CORE                                    |
| backend/app/domain/ · backend/app/services/{strategy,engine.py} · security/      |
|  - domain/trading/: money.py (Decimal <=2dp), offer.py, brief.py (ReservationPrice)
|  - domain/policies/: reservation.py (THE invariant), acceptance.py               |
|  - domain/negotiation/: state.py (NegotiationState), actions.py (AgentAction)    |
|  - services/strategy/: concession.py (anchored Boulware + margin, 12 rounds)     |
|  - services/engine.py: strategy -> policy-guarded state -> safe fallback         |
|  - security/redaction.py: outbound secret-leak detector (mentions_secret)        |
+----------------------------------------------------------------------------------+
```

### Module Dependency Rule

`backend/app/domain/` imports **nothing** from `services/`, `api/`, `auth/`, `security/`, or any LLM/ML library. `backend/app/services/ml/` imports **nothing** from `ReservationPrice`, `domain/policies/`, or `NegotiationState`.

---

## 3. Backend Package Structure (`backend/app/`)

| Package | Responsibility | Key Components |
|---|---|---|
| `domain/trading/` | Monetary & brief primitives | `money.py` (`Currency`, `to_price`, `Decimal` ≤2 dp), `offer.py` (`Offer`, `Offer.total`), `brief.py` (`Scenario`, `BriefSet`, `Role`, `ReservationPrice`) |
| `domain/policies/` | Hard trading invariants (independent review required) | `reservation.py` (`buyer <= limit`, `seller >= limit`), `acceptance.py` (`validate_terms`, `Violation`) |
| `domain/negotiation/` | Authoritative state machine | `state.py` (`NegotiationState`, `Status`, `accept_opponent_offer`, `record_opponent_acceptance`, `record_agent_offer`, `register_message`), `actions.py` (`AgentAction`) |
| `services/strategy/` | Deterministic pricing & concession | `concession.py` (anchored Boulware + margin, split-the-difference, `max_turns=12` per ADR-0006, `stagnant_weight=0.5` per ADR-0005) |
| `services/engine.py` | Policy-guarded turn execution | Bridges strategy recommendations to `NegotiationState`; converts any policy block into a safe counter, rejection, or clarification |
| `services/nlu/` | Untrusted opponent text parsing | `rules.py` (deterministic parser + ambiguity/total/currency/third-party flags), `llm_extractor.py` (schema-validated LLM extraction with rule fallback), `parsed.py` |
| `services/dialogue/` | Trilingual conversation & reply safety | `agent.py` (`NegotiationAgent`: text → engine → phrasing, idempotent by `message_id`), `phrasing.py` (trilingual `en`/`sn`/`nd` templates + `LLMPhraser` output validator) |
| `services/assist/` | Read-only Help Guide (`POST /api/assist`) | `service.py`, `guide.py`, `rules.py` — answers questions and drafts counters in `en`/`sn`/`nd` using only public `SessionView` & scenario metadata |
| `services/llm/` | Provider abstraction & governance | `provider.py`, `openai_compat.py` (OpenAI-compatible adapter, pinned `LLM_MODEL` per ADR-0006), `mock.py`, `guard.py` (`SecretGuardedProvider`), `structured.py`, `metrics.py` (`UsageMeter` + `model_mismatches`) |
| `services/ml/` | Advisory Smart Agriculture & Smart City ML (ADR-0008) | `data/mbare_musika_market_dataset.csv` (~2,400 rows), `data/mbare_musika_negotiations_dataset.csv` (~1,200 rows), `PriceForecaster`, `DealClassifier`, `AnomalyDetector` (IsolationForest + z-score + Total-vs-Unit Fat-Finger Guard) |
| `services/evaluation/` | Regression & live-eval harnesses | `selfplay.py`, `opponents.py` (7 scripted personas), `benchmark.py` (280-run matrix), `live_eval.py` (opt-in LLM provider eval) |
| `security/` | Outbound leak prevention | `redaction.py` (`mentions_secret` guard checked before sending replies) |
| `auth/` | First-party fintech auth & CDPA rights (ADR-0007) | `passwords.py` (scrypt), `policy.py` (NIST 800-63B + blocklist), `store.py` (SQLite WAL), `throttle.py`, `service.py`, `routes.py`, `middleware.py`, `audit.py`, `cli.py` (local admin CLI) |
| `api/` | FastAPI HTTP surface (contracts v1.0–v1.5) | `main.py`, `schemas.py`, `sessions.py`, `ratelimit.py` (`SlidingWindowLimiter`) |

---

## 4. End-to-End Request & Message Flows

### 4.1 Inbound Negotiation Message Flow (`POST /api/sessions/{id}/messages`)

```text
HTTP Request (mbt_session cookie + X-MBT-CSRF: 1 + Origin + { message_id, text, language })
  │
  ├─► SecurityHeadersMiddleware (assigns/propagates X-Request-ID; sets CSP/HSTS/XFO headers)
  ├─► CORSMiddleware (explicit CORS_ORIGINS; credentials enabled; wildcard forbidden)
  ├─► BodySizeLimitMiddleware (rejects > 64 KiB pre-parse with 413 payload_too_large)
  ├─► auth_gate (validates SHA-256 session token, 15m idle / 8h absolute TTL, CSRF & Origin)
  ├─► SlidingWindowLimiter (per-user sliding window -> 429 rate_limited + Retry-After)
  ├─► SessionStore.get(session_id, user_id) (owner check; non-owners get 404 session_not_found)
  │
  ▼ [Inside per-session threading.Lock]
  ├─► Deduplicate by message_id (idempotent replay returns prior view)
  ├─► NLU Extract (services/nlu/): rules.py + optional LLM provider llm_extractor (fallback on ambiguity)
  │     └─ Flags totals, multiple prices, foreign currency, vague assent, third-party anchors
  ├─► Engine & Strategy (services/engine.py + services/strategy/concession.py):
  │     └─ Updates NegotiationState -> Strategy recommends AgentAction
  │     └─ Policy gate (domain/policies/): validates role, currency, unit, qty, Decimal <=2dp,
  │        and ReservationPrice invariant; any block falls back to safe counter/clarify
  ├─► Trilingual Reply Phrasing (services/dialogue/phrasing.py, en | sn | nd):
  │     └─ Phrases from {action, public terms} only; validates exact terms & no unsolicited deal wording
  ├─► Outbound Secret Guard (security/redaction.py -> mentions_secret()): blocks any limit leak
  ├─► Durable Deal Audit (if terminal AGREED or ENDED_NO_DEAL):
  │     └─ Persists idempotent public-only record into SQLite deal_audit + emits mbaretrade.audit JSON
  └─► Returns public SessionView (never includes ReservationPrice or internal strategy internals)
```

### 4.2 Advisory ML Intelligence Flow (`/api/ml/*` — ADR-0008)

```text
Authenticated Request (GET /api/ml/overview | /dataset/sample; POST /api/ml/forecast | /check-offer)
  │
  ├─► Same Security Middleware + auth_gate + CSRF (on POST) + per-user rate limiting
  ├─► Validates public input features (scenario_id, season_month, lorry_arrivals,
  │   rainfall_index, fuel_index, spoilage_hours, bay_occupancy_pct, proposed_unit_price,
  │   quantity, role, turn_number, language in {en, sn, nd})
  ├─► Lazy In-Process Model Cache (trained deterministically from CSVs with random_state=42,
  │   80/20 split; zero .pkl deserialization)
  │     ├─ PriceForecaster -> fair clearing price (2-dp Decimal string in native currency) + [low, high]
  │     ├─ DealClassifier  -> deal_probability (0..1) + posture (strong | balanced | risky)
  │     └─ AnomalyDetector -> anomaly severity (none | caution | extreme), z-score,
  │                           suspected_total_confusion + suggested_unit_price
  └─► Returns strictly advisory JSON + trilingual summary (en | sn | nd);
      never reads ReservationPrice and never mutates NegotiationState
```

---

## 5. Negotiation State Machine & Binding Rules

```text
                  ┌──────────────────────────────────────────┐
                  │                  ACTIVE                  │
                  │  (at most 1 outstanding proposal/side;   │
                  │   new proposal supersedes prior one;     │
                  │   max 40 messages hard session cap)      │
                  └──────┬────────────────────────────┬──────┘
                         │                            │
  accept_opponent_offer()│                            │ walk_away() / deadline /
  OR record_opponent_    │                            │ no-ZOPA refusal
  acceptance()           │                            │
  [policy validate_terms │                            │
   MUST pass]            v                            v
                +-----------------+         +-------------------+
                |     AGREED      |         |   ENDED_NO_DEAL   |
                |   (terminal)    |         |    (terminal)     |
                +-----------------+         +-------------------+
```

- `AGREED` and `ENDED_NO_DEAL` are strictly terminal; subsequent non-replay messages return `409 session_closed`.
- Both agent proposals (`record_agent_offer`) and deal acceptances pass the deterministic reservation boundary check (`buyer <= limit`, `seller >= limit`) so an opponent accepting our standing offer can never produce an out-of-bounds agreement.
- Explicit binding safeguards (ADR-0005): vague assent ("ok", "fine", "sure") triggers confirmation (`confirm_vague`); inferred currency or quantity restates exact terms (`confirm_terms`); total-lot quotes always trigger `clarify_total` without inferring unit price.

---

## 6. Secret Boundary, Authentication & Persistence

### 6.1 Secret Boundary (`ReservationPrice`)

`ReservationPrice` (`backend/app/domain/trading/brief.py`) redacts `__repr__`, `__str__`, and `__format__`, and raises on pickling, `copy.deepcopy`, and JSON serialisation. The underlying `Decimal` is accessible solely via `reveal_to_policy()`.

**Allowed call sites for `reveal_to_policy()`** (audited via grep/tests):
1. `backend/app/domain/policies/reservation.py`
2. `backend/app/services/strategy/*`
3. `backend/app/security/redaction.py`

### 6.2 Authentication, Middleware & SQLite Persistence (ADR-0007)

- **Passwords:** Stdlib `hashlib.scrypt` (`N=2^15`, `r=8`, `p=3`, 16-byte salt, 32-byte key), constant-time `hmac.compare_digest`, NIST 800-63B policy (12–128 chars, NFKC normalised, common-password blocklist, no email local part ≥ 3 chars).
- **Sessions & Cookies:** 256-bit CSPRNG opaque tokens; only `SHA-256` hashes are persisted. Cookie `mbt_session` is `HttpOnly; Secure; SameSite=Strict; Path=/api`. Server-side timeouts: **15 min idle**, **8 h absolute**.
- **CSRF & Abuse Protection:** State-changing requests require `X-MBT-CSRF: 1` and an allowed `Origin`. Login throttling locks accounts after 5 failures / 15 min, caps IPs at 20 failures / 15 min, and caps sign-ups at 10 / IP / hour (`429` + `Retry-After`).
- **SQLite Schema (`data/mbaretrade.db`, WAL mode, serialised process lock):**
  - `users` — account credentials & password-change timestamps
  - `auth_sessions` — hashed tokens, `created_at`, `last_seen`, revocation state
  - `login_attempts` — account/IP lockout tracking
  - `deal_audit` — idempotent (`UNIQUE(session_id)`) public-only commercial record of every terminal deal (`ts`, `request_id`, `user_id`, `session_id`, `scenario_id`, `agent_role`, `status`, `turn`, `unit_price`, `quantity`, `currency`, `total_price`). On CDPA account deletion (`POST /api/auth/delete-account`), `deal_audit.user_id` is set to `NULL` to erase PII while preserving the commercial audit ledger.
- **Audit Logging (`mbaretrade.audit`):** Structured JSON lines with `X-Request-ID` correlation and `HMAC-SHA256(AUTH_AUDIT_PEPPER, email)[:16]` identifiers for auth lifecycle, `csrf_failed`, `access_denied`, `rate_limited`, `deal_agreed`, and `deal_ended`.

---

## 7. Frontend Architecture (`frontend/`)

Built on **Next.js 16.5 (App Router)**, **React 19**, **Tailwind CSS 4**, **Radix UI**, and **TypeScript (`strict: true`)**:

| Area | Key Modules / Routes | Architectural Highlights |
|---|---|---|
| **Auth & Route Guard** | `app/(auth)/{signin,signup}/`, `app/(app)/account/`, `components/auth/auth-gate.tsx` | Cookie-backed session checks (no silent offline mock fallback); idle-timeout warning ≥ 60 s before expiry (WCAG 2.2.1); CDPA self-service data export & account deletion; legal pages (`/privacy`, `/terms`). |
| **Trading Workspace** | `app/(app)/page.tsx`, `components/workspace/*` | Simple & Detailed views, visual Price Rail, Confirm-Before-Binding dialog before accepting terms, real-time offer sanity alerts, and Help Guide drawer (`components/helper/`). |
| **Trilingual i18n (`en`, `sn`, `nd`)** | `lib/i18n/{types,dictionaries}.ts`, `components/language-{provider,switcher}.tsx` | Complete English, chiShona, and isiNdebele dictionaries synchronised with backend `language` requests across negotiations, Guide, and ML advisories. |
| **Two-Way Voice-over-Text** | `hooks/{speech,tts}-controller.ts`, `components/voice-input.tsx` | Framework-free STT & TTS state machines unit-tested in Node; STT populates the composer for explicit user review (never auto-sends or auto-binds); TTS selects voices along BCP-47 priority chains (`sn-ZW → sn → en-ZA → en`; `nd-ZW → nd → zu-ZA → en-ZA → en`). |
| **Verifiable PNG Deal Receipts** | `lib/receipt-image.ts`, `components/workspace/{deal-receipt,receipt-export}.ts` | Pure SVG → Canvas renderer producing `1080×1360` light/dark PNG receipts (`mbaretrade-receipt-{scenario}-{id}.png`) with `MBT-XXXXXXXX` reference code, deterministic visual barcode, strict XML escaping, and strictly public `SessionView` fields. |
| **Smart Agri & Smart City UI** | `app/(app)/intelligence/` (ADR-0008), `components/market/*`, `lib/market-*.ts` | Interactive commodity fair-price forecaster, live offer fat-finger & deal-probability checker, Harare Mbare Musika bay-occupancy pulse, NDS2 KPI cards, and dataset explorer powered by `/api/ml/*`. |
| **Operational Outage UI** | `app/maintenance/page.tsx`, `components/maintenance-page.tsx`, `lib/maintenance.ts`, `hooks/use-countdown.ts` | Dedicated `/maintenance` screen with live countdown timer (`?until=<ISO>`, `?in=<seconds>`, `NEXT_PUBLIC_MAINTENANCE_UNTIL`, `?preview=1`) and automatic recovery probe (`/api/auth/me`). |

---

## 8. Deployment & Operational Constraints

- **Single-Worker Process Model:** Active negotiation sessions live in an in-memory `SessionStore` protected by per-session locks; deploy FastAPI with `--workers 1` until sessions move to Redis/PostgreSQL. User accounts and `deal_audit` persist durably in SQLite (`AUTH_DB_PATH`).
- **LLM Modes:** Default `LLM_PROVIDER=mock` performs zero external calls. Live `LLM_PROVIDER=openai` requires `LLM_API_KEY` and a pinned `LLM_MODEL` (`gpt-4o-mini`; router aliases such as `*/auto` is refused per ADR-0006).
- **Operational Docs:** See `docs/runbooks/operations.md`, `docs/runbooks/auth.md`, and `docs/runbooks/live-llm.md` for secret rotation, SQLite backup/restore, and opt-in live evaluation procedures.
