# MbareTrade AI

**An AI trading agent that haggles over produce prices like a Mbare Musika trader and can never be talked past its limit.**

[![CI](https://github.com/LibertyMrape/mbaretrade-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/LibertyMrape/mbaretrade-ai/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Next.js 16](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![Backend tests](https://img.shields.io/badge/backend%20tests-4%2C328%20passing-brightgreen)
![Frontend tests](https://img.shields.io/badge/frontend%20tests-83%20passing-brightgreen)

MbareTrade AI is a negotiation agent for the wholesale produce market at Mbare Musika, Harare. It takes either side,
buyer or seller, in **US dollars or ZiG** (never converting between them), and haggles in plain text or voice in
**English, chiShona and isiNdebele**. A language model reads messages and words replies. **Deterministic Python
decides every price and every acceptance**, so prompt injection, sweet talk or a "total vs per-unit" trick cannot make
it agree outside its confidential limit.

**Try it live:** https://mbaretrade-ai.vercel.app (deployment coming soon). **Or in 30 seconds locally:** run it (below) or deploy your own copy ([docs/DEPLOY.md](docs/DEPLOY.md)). On the sign-in page
click **Try the demo (no sign-up)**, skip the intro, pick a stall and press **Start haggling**. Demo mode needs
**no API keys**: a deterministic mock stands in for the LLM.

| Landing (one-click demo) | Negotiation in progress |
|---|---|
| ![Sign-in page with the Try the demo button](docs/screenshots/01-landing.png) | ![Price rail, transcript and terms during a negotiation](docs/screenshots/02-negotiation.png) |
| **Same negotiation in chiShona** | **Guide (read-only help assistant)** |
| ![The trading floor in chiShona](docs/screenshots/03-chishona.png) | ![The Guide answering a question beside the negotiation](docs/screenshots/04-guide.png) |

<details><summary>Market prices page (advisory model, synthetic demo series)</summary>

![Market prices with a modelled fair-price range and price history](docs/screenshots/05-market.png)
</details>

## Architecture

```mermaid
flowchart LR
  U[Trader: browser<br/>text or voice, en/sn/nd] --> FE[Next.js 16 frontend<br/>i18n, Web Speech, price rail]
  FE -- "/api/* (same origin, proxied)" --> API[FastAPI<br/>auth gate, CSRF, rate limits]
  API --> AG[NegotiationAgent]
  AG --> NLU[Read the message<br/>rule parser, then LLM extractor<br/>schema-validated, with fallback]
  NLU --> ENG[Deterministic engine<br/>Decimal money, state machine,<br/>AcceptancePolicy, ReservationPrice]
  ENG --> STR[Strategy<br/>anchored Boulware concessions]
  STR --> ENG
  ENG --> PH[Phrase the reply<br/>templates or LLM, validated:<br/>numbers must match the engine]
  PH --> GRD[SecretGuardedProvider<br/>refuses any prompt containing the limit]
  GRD --> LLM[(LLM: deterministic mock by default,<br/>any OpenAI-compatible API optional)]
  API --> ML[Advisory ML<br/>price bands, deal odds, fat-finger check]
  API --> DB[(SQLite<br/>users, sessions, deal_audit)]
  ML -. advice only, never sees the limit .-> FE
```

## Key design decisions

- **The LLM advises; deterministic code authorises** ([ADR-0001](docs/decisions/0001-deterministic-core-llm-never-sees-limit.md)).
  The reservation price is wrapped in `ReservationPrice`. Only the acceptance policy can read it, and it is never placed
  in a prompt. `SecretGuardedProvider` is a second line of defence: it refuses any prompt that contains the limit.
  An LLM-written reply is used only if it keeps the engine's exact terms and adds no new numbers or deal words;
  otherwise a deterministic template is sent.
- **Exact money, no silent conversion.** Prices are `Decimal` with at most 2 dp, and floats are rejected at the boundary
  ([ADR-0002](docs/decisions/0002-price-precision.md)). USD and ZiG are never converted
  ([ADR-0003](docs/decisions/0003-no-currency-conversion.md)).
- **Explicit binding rules.** A deal binds only on a clear acceptance of exact terms. Vague "ok" messages and
  total-vs-unit confusion lead to a clarifying question, not a deal
  ([ADR-0005](docs/decisions/0005-dialogue-binding-rules.md)).
- **Offline-first and testable.** The default provider is a deterministic mock, so the whole suite runs without network
  access. Live mode must name a pinned model; router aliases are refused
  ([ADR-0006](docs/decisions/0006-turn-budget-and-pinned-model.md)).
- **Advisory ML stays advisory** ([ADR-0008](docs/decisions/0008-advisory-ml-price-band.md)). Fair-price bands and
  deal-closing odds are shown to the user and never move a proposal across the limit.
- **Real authentication** ([ADR-0007](docs/decisions/0007-authentication.md)): scrypt, opaque `HttpOnly`/`SameSite=Strict`
  cookies, CSRF header plus Origin check, lockouts, per-user ownership, account export and deletion. The demo guest
  login is off by default and changes none of these rules.

## Tests

| Suite | Result (local run, 2026-12-10) |
|---|---|
| Backend `pytest` (unit, adversarial and red-team, integration, regression self-play) | **4,328 passed**, 1 skipped (opt-in live LLM), 20 xfailed (strict xfails pinning known, documented weaknesses) |
| Frontend `node --test` (voice, i18n, auth, receipts, market client) | **83 passed** |
| Frontend `eslint`, `tsc --noEmit`, `next build` | pass |
| `ruff check backend` | pass |
| `npm audit --audit-level=high` | 0 vulnerabilities |

CI (`.github/workflows/ci.yml`) runs the same checks plus a secret-hygiene job.

## Quick start

```bash
# Backend (Python 3.12)
cd backend
python -m pip install -e ".[dev]"
DEMO_MODE=true python -m uvicorn app.api.main:app --port 8000

# Frontend (Node 22), in a second terminal
cd frontend
npm ci
NEXT_PUBLIC_DEMO_LOGIN=1 npm run dev      # http://localhost:3000 -> Try the demo
```

To try the UI without the Python backend, run `NEXT_PUBLIC_USE_MOCK=1 npm run dev`, which uses an in-browser mock.

## Data, scope and honesty notes

- `practice_briefs.json` holds ten **original demo scenarios** (potatoes, tomatoes, maize, beans, cabbages and more;
  wide, tight and no-deal price overlaps; USD and ZiG). All prices and limits are **illustrative, not market data**.
  Turn limits and scoring are the project's own documented assumptions (ADR-0005, ADR-0006).
- The market, logistics and SMS features use a **synthetic** Oct 2025 to Dec 2026 price series when the WFP artifact is
  absent (labelled as synthetic in the UI and API). With the artifact, they use the public
  [WFP VAM food prices for Zimbabwe](https://data.humdata.org/dataset/wfp-food-prices-for-zimbabwe) dataset (HDX,
  CC BY-IGO), which is historical and monthly. The `/intelligence` ML layer trains on **generated synthetic** datasets.
  None of these is a live or official price feed.
- Independent project by Liberty Murape. Licensed under [MIT](LICENSE).

---

## Capstone, NDS2 & Architecture Highlights

- **Capstone design report, NDS2 alignment & commercialisation:** [`docs/capstone/`](docs/capstone/) — problem context, hybrid deterministic + advisory ML design, Zimbabwe NDS2 (2026–2030) alignment, ethics and data, evaluation plan, and a commercialisation sketch.
- **System Architecture (v2.0):** [`docs/architecture.md`](docs/architecture.md) — layered architecture, inbound message & ML data flows, state machine, secret boundary, SQLite schema, and Next.js 16 frontend design.
- **API Contracts (v1.0–v1.5):** [`docs/api-contracts.md`](docs/api-contracts.md) — trading, Guide, OWASP ASVS L2 auth, trilingual `language`, and `/api/ml/*` endpoints.

## Status

- **M2 – Trading core:** deterministic money (`Decimal`, max 2 dp, zero rounding across limits), offers, briefs, `ReservationPrice`, acceptance policy, negotiation state machine, strict `USD`/`ZiG` separation, and outbound secret redaction (ADR-0001–ADR-0003).
- **M3 – Negotiation intelligence:** OpenAI-compatible LLM adapter with a configurable, pinned model (`LLM_MODEL`, default `gpt-4o-mini`; ADR-0004, ADR-0006), deterministic mock provider, rule parser + schema-validated LLM extractor with fallback, anchored Boulware concession strategy (12-round budget), and validated reply phrasing behind `SecretGuardedProvider`.
- **M4 – API & UI:** FastAPI backend (`backend/app/api/`), terminal client (`app.cli`), and Next.js 16.5 / React 19 trading console (`frontend/`).
- **M5 & M6 – Security & evaluation:** adversarial and red-team test suites, 280-run scripted self-play benchmark (mock), and opt-in live LLM evaluation (`python -m app.services.evaluation.live_eval`; reports written locally under gitignored `eval/results/`).
- **M7 – Guide, Trilingual & Voice-over-Text UX:** read-only Help Guide (`POST /api/assist`) guarded against all brief limits, Simple/Detailed views, confirm-before-binding dialog, full **English / chiShona / isiNdebele (`en`, `sn`, `nd`)** parity across UI and API (v1.4), and two-way Voice-over-Text (Web Speech STT with review-before-send + SpeechSynthesis TTS with `sn-ZW`/`nd-ZW`/`zu-ZA`/`en-ZA` voice fallback).
- **M8 – First-party auth, receipts & operational resilience (ADR-0007):** OWASP ASVS L2 scrypt auth, SQLite user & tamper-evident `deal_audit` store (`data/mbaretrade.db`), opaque `mbt_session` cookies (`HttpOnly; Secure; SameSite=Strict; Path=/api`), CSRF header + Origin enforcement, per-user ownership/quotas/rate limits, brute-force lockout, Zimbabwe CDPA account export & deletion, 64 KiB body cap, security headers, `X-Request-ID` audit logging, high-resolution **`1080×1360` verifiable PNG Deal Receipts** (`MBT-XXXXXXXX`), and a dedicated **`/maintenance` outage countdown page** (`?until=`, `?in=`, `NEXT_PUBLIC_MAINTENANCE_UNTIL`).
- **ML Smart Agriculture & Smart City Layer (ADR-0008, API v1.5):** strictly advisory `scikit-learn` processing layer (`backend/app/services/ml/`, `/api/ml/*`, and `/intelligence` dashboard) trained reproducibly in-process (`random_state=42`, zero `.pkl` artifacts) on **synthetic** Mbare Musika market (`3,000` rows) and negotiation (`1,500` rows) datasets—delivering native-currency `PriceForecaster` bands, `DealClassifier` closing probabilities, `AnomalyDetector` + Total-vs-Unit fat-finger protection, and Harare Mbare Musika bay-occupancy telemetry.

See [`docs/non-functional-requirements.md`](docs/non-functional-requirements.md), and [`docs/decisions/`](docs/decisions/).

## Layout

```text
backend/app/domain/             money, offers, briefs, reservation policy, negotiation state
backend/app/services/ml/        advisory ML layer: CSV datasets, PriceForecaster, DealClassifier, AnomalyDetector (ADR-0008)
backend/app/services/strategy/  concession strategy (anchored Boulware + margin, split-the-difference)
backend/app/services/nlu/       opponent-message reading: rule parser + LLM extractor with fallback
backend/app/services/dialogue/  NegotiationAgent (text -> engine -> reply), trilingual phrasing + validator
backend/app/services/assist/    Guide help assistant (read-only public context, secret-guarded, en/sn/nd)
backend/app/services/llm/       provider interface, OpenAI-compatible adapter, mock, secret guard, metrics
backend/app/auth/               first-party auth: scrypt, SQLite store + deal_audit, throttle, audit, middleware, CLI
backend/app/api/                FastAPI app (v1.5), session store, per-user rate limiter
backend/app/cli.py              play against the agent in a terminal
backend/tests/                  unit / adversarial / integration / regression / live
frontend/                       Next.js 16.5 console (workspace, /intelligence, /account, /maintenance, PNG receipts, i18n, voice)
docs/                           architecture, API contracts, threat model, ADRs, runbooks, DEPLOY.md, capstone/
practice_briefs.json            ten original demo scenarios (illustrative prices; copy bundled in backend/app/data/)
```

## Setup and tests

Requires **Python ≥ 3.12** and **Node 22+**.

1. Copy `.env.example` to `.env` (gitignored; never commit `.env`):
   - Default mode is **mock** (`LLM_PROVIDER=mock`, no network calls).
   - For local plain-HTTP dev on a non-localhost origin, adjust `CORS_ORIGINS` / `AUTH_COOKIE_SECURE` as documented in `.env.example`.

2. **Backend:**
   ```bash
   cd backend
   python -m pip install -e ".[dev]"
   python -m pytest                      # full test suite (mock mode, no network)
   python -m pytest tests/regression -v  # self-play regression over every demo scenario
   ruff check .                          # lint
   ```

3. **Frontend:**
   ```bash
   cd frontend
   npm ci
   npm test                              # unit tests (voice, i18n, auth, maintenance, PNG receipts)
   npm run lint                          # ESLint
   npx tsc --noEmit                      # TypeScript strict check
   npm run build                         # production build check
   ```

Mock and self-play test runs verify deterministic policy, security, ML holdout, and API invariants in mock mode only — **they are not live-model evidence**. For opt-in live LLM checks, see `docs/runbooks/live-llm.md`.

## Run

### Backend API & CLI

```bash
cd backend
python -m app.cli MB01 seller                         # play in the terminal: the agent sells, you buy
python -m uvicorn app.api.main:app --port 8000       # FastAPI server (set API_DOCS_ENABLED=1 for /api/docs)
```

Admin CLI for managing local accounts (`AUTH_DB_PATH`, default `data/mbaretrade.db`):

```bash
cd backend
python -m app.auth.cli create-user --email trader@example.com --name "Trader"
python -m app.auth.cli reset-password --email trader@example.com
```

### Frontend console

```bash
cd frontend
npm run dev                                          # development server on http://localhost:3000
# or production:
npm run build && npm run start
```

Live mode (`LLM_PROVIDER=openai`) requires `LLM_API_KEY`; `LLM_BASE_URL` (any OpenAI-compatible endpoint) and `LLM_MODEL` are optional (ADR-0006; router aliases such as `*/auto` are refused). Live mode sends only public brief fields and opponent text to the provider, never the reservation limit. See `docs/runbooks/operations.md` for production deployment, secret rotation, SQLite backup/restore, and incident response.

## Known limitations

- Turn limits, scoring, and what counts as a binding acceptance are the project's own documented assumptions (ADR-0005, ADR-0006).
- The rule parser asks for clarification rather than guessing when a message holds several prices; live mode handles richer language.
- Active negotiation sessions are held in memory (`--workers 1` required): a process restart drops active negotiations, while user accounts and terminal `deal_audit` records persist in SQLite.
- The `/intelligence` ML layer trains on synthetic, generated datasets; its metrics show the pipeline works, not real-world accuracy. Real bay-occupancy or weighbridge data would need a data partner.
