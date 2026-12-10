# Non-functional requirements and compliance

- Status: draft v1, 2026-12-08. Owner: project maintainer.
- Scope: fintech-grade NFRs for MbareTrade AI, including those nobody asked for explicitly.
- Baselines:
  - OWASP ASVS 4.0.3 Level 2.
  - Zimbabwe Cyber and Data Protection Act [Chapter 12:07] (CDPA) plus GDPR-style principles.
  - WCAG 2.2 AA.
  - ADR-0001..0007.
- Not legal advice. Treat each CDPA item as "confirm with counsel before production".

## How to read this

| Field | Meaning |
|---|---|
| Priority | **Must**: release blocker for a fintech app. **Should**: expected by a reviewer; schedule it. **Could**: nice to have. |
| Status | **Met**: evidence verified in code or tests on 2026-12-08. **Partial**: some evidence, with a named gap. **Gap**: nothing found. **In progress**: being built now under ADR-0007 (code exists in `backend/app/auth/` or is planned, but is not yet wired into the API). **Unverified**: plausible, but not measured or checked. |
| Evidence | `file:line` paths are relative to the repo root. Test names are pytest functions. |

### Verification run (2026-12-08, this audit)

| Check | Actual result |
|---|---|
| `cd backend && python -m pytest` | **1640 passed, 1 skipped, 12 xfailed** in 25.7 s (mock only: not live-model evidence) |
| `ruff check backend` | **8 findings** (UP035 ×2, UP037 ×4, E501 ×1, SIM101 ×1). The task board says "ruff clean"; the likely cause is newer ruff rules (0.17.6). |
| `npm run lint` (frontend) | clean |
| `npx tsc --noEmit` (frontend) | exit 0 (`strict: true`) |
| `npm test` (frontend) | 7 pass, 0 fail (speech controller only) |
| `npm audit` (all deps) | 0 vulnerabilities (info/low/moderate/high/critical all 0) |
| `pip-audit` | **not run**: the tool is not installed |
| `git ls-files` | **0 tracked files, no commits.** The whole project is untracked (see Alarming findings). |
| Auth wiring | `backend/app/auth/{audit,config,passwords,policy,store,throttle}.py` exist. **No route** in `backend/app/api/main.py:96-166` uses them yet. |

---

## 1. Catalogue

### 1.1 Security: authentication (ASVS V2)

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| SEC-AUTH-01 | Every endpoint except `GET /api/health`, `POST /api/auth/signup` and `POST /api/auth/signin` requires an authenticated user. | A test enumerates `app.routes` and asserts 401 `unauthenticated` without a cookie on every non-allow-listed route. | Must | In progress | Contract `docs/api-contracts.md` "Authentication (v1.1)". Today **no route has an auth dependency** (`backend/app/api/main.py:96-166`). |
| SEC-AUTH-02 | Passwords are stored only as scrypt (N=2^15, r=8, p=3, 16 B salt, 32 B key), versioned, and compared in constant time. | Unit test round-trips the hash; DB contains no plaintext; `hmac.compare_digest` is used. | Must | In progress | `backend/app/auth/passwords.py:59` (`hashlib.scrypt`), `:78` (`compare_digest`) |
| SEC-AUTH-03 | Password policy follows NIST 800-63B: 12–128 chars, NFKC, blocklist, no email local part, no composition rules, no truncation. | Boundary tests at 11/12/128/129 chars; a blocklisted password gives 422 `weak_password`. | Must | In progress | `backend/app/auth/policy.py`, `backend/app/auth/data/common_passwords.txt` |
| SEC-AUTH-04 | Brute force is limited: 5 failures per account in 15 min locks for 15 min; 20 failures per IP in 15 min; sign-up 10 per IP per hour; `Retry-After` is set. | Tests at the 5th, 6th and 21st attempt; header present. | Must | In progress | `backend/app/auth/throttle.py` |
| SEC-AUTH-05 | Sign-in failures are indistinguishable: same code, message and approximate time for an unknown email and a bad password. | Timing test: the dummy hash is checked for unknown emails; the body is identical. | Must | In progress | Contract "Sign-in failures" |
| SEC-AUTH-06 | A user can enrol TOTP MFA (RFC 6238), with one-time recovery codes; step-up MFA applies to password change and account deletion. | Sign-in with MFA enrolled needs a valid code; a reused code is rejected; recovery codes are single-use. | Should | Gap | ADR-0007 "Not yet covered" |
| SEC-AUTH-07 | The email address is verified before the account can transact. | An unverified account cannot create a session; the token expires in ≤ 24 h and is single-use. | Should | Gap | ADR-0007 (needs an email provider) |
| SEC-AUTH-08 | Self-service password reset by single-use, ≤ 30 min token; reset revokes every session. | Token reuse fails; old sessions return 401 after reset. | Should | Gap | ADR-0007 lists only an admin CLI reset |
| SEC-AUTH-09 | Breached-password check (k-anonymity range query) when the owner permits an external call. | Opt-in flag; a known-breached password is rejected. | Could | Gap | ADR-0007 (external service) |
| SEC-AUTH-10 | Password change requires the current password, rotates the session and revokes the user's other sessions. | Test: after the change the old cookie elsewhere returns 401. | Must | In progress | Contract `POST /api/auth/password` |
| SEC-AUTH-11 | The user is told about security events: new sign-in, password change, lockout. | In-app notice now; email once SEC-AUTH-07 exists. | Could | Gap | None |

### 1.2 Security: session management (ASVS V3)

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| SEC-SESS-01 | The session token is an opaque 256-bit CSPRNG value; only its SHA-256 is stored. | DB inspection shows no raw tokens. | Must | In progress | `backend/app/auth/store.py:24-25` (`token_sha256` primary key) |
| SEC-SESS-02 | The cookie `mbt_session` is `HttpOnly; Secure; SameSite=Strict; Path=/api`. | Integration test asserts every attribute. `Secure` is off only with `AUTH_COOKIE_SECURE=0`. | Must | In progress | Contract "Transport rules" |
| SEC-SESS-03 | Idle timeout 15 min, absolute 8 h, both enforced server-side. | Clock-injected tests at 14:59 / 15:00 / 15:01 and at 8 h ± 1 s. | Must | In progress | Contract; `backend/app/auth/config.py` |
| SEC-SESS-04 | A new token is issued at sign-in and password change (no fixation). | Pre-auth cookie ≠ post-auth cookie. | Must | In progress | Contract "Rotation" |
| SEC-SESS-05 | Sign-out and sign-out-all revoke server-side, not only by clearing the cookie. | A replayed old cookie returns 401. | Must | In progress | `backend/app/auth/store.py:140-150` |
| SEC-SESS-06 | The user can list active sessions (device, IP prefix, created, last seen) and revoke one. | `GET /api/auth/sessions`, `DELETE /api/auth/sessions/{id}`; the UI lists them on `/account`. | Should | Gap | Not in the v1.1 contract |
| SEC-SESS-07 | The UI warns before the idle timeout and lets the user extend (also WCAG 2.2.1). | Warning ≥ 60 s before expiry; "Stay signed in" slides the timeout. | Must | In progress | Task board M8 frontend row |
| SEC-SESS-08 | Browser state tied to a user is cleared at sign-out. | After sign-out, `localStorage["mbaretrade.session_id"]` is removed. | Should | Partial | `frontend/lib/session-store.ts:23-29` has `clearSessionId`. No sign-out call site yet. |

### 1.3 Security: access control (ASVS V4)

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| SEC-AC-01 | A negotiation session is owned by its creator. Any other user gets 404 `session_not_found`, for GET, POST messages and assist. | Two-user integration test on all three routes. | Must | In progress | Today access is a bearer capability: any holder of the 128-bit id can read and post (`main.py:117-139`, `sessions.py:104`). The isolation test only checks id separation (`test_sessions_are_isolated`). |
| SEC-AC-02 | `/api/assist` with a `session_id` applies the same ownership rule. | As above. | Must | In progress | `main.py:150-156` (`store.peek`, no owner check today) |
| SEC-AC-03 | Operational endpoints (`/api/metrics`, `/api/docs`, `/api/openapi.json`) are disabled or admin-only outside dev. | With `APP_ENV=prod` they return 404. | Should | Gap | `main.py:56` (docs always on), `main.py:163-166` (metrics public) |
| SEC-AC-04 | Deny by default: a new route is protected unless explicitly allow-listed. | Route-enumeration test (see SEC-AUTH-01) fails CI on an unprotected route. | Must | Gap | None |
| SEC-AC-05 | Administrative actions (user reset or disable) are available only through a local CLI, never over HTTP. | No admin HTTP route exists; the CLI writes an audit event. | Should | In progress | ADR-0007 ("admin CLI reset") |

### 1.4 Security: input validation and output encoding (ASVS V5)

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| SEC-VAL-01 | Every request body is schema-validated, and unknown fields are rejected. | 422 on extra keys. | Must | Met | `backend/app/api/schemas.py:67,74,86,92` (`extra="forbid"`); `test_wrong_content_type_or_shape_never_reaches_the_agent` |
| SEC-VAL-02 | Field lengths are bounded (text 2000, question 500, history 6×1000, ids 64). | 413 or 422 above the limit. | Must | Met | `schemas.py:68,75,88,94-95`; `main.py:132-133,144-146`; `test_oversized_body_is_rejected` |
| SEC-VAL-03 | A global request-body byte cap (e.g. 64 KiB) applies **before** JSON parsing, on every route. | A 10 MB body gets 413 without being buffered in full. | Must | Gap | `test_oversized_body_is_rejected` sends about 4.5 MB, which is fully parsed before the route returns 413. There is no ASGI body-size limit. |
| SEC-VAL-04 | Validation errors never reflect attacker input. | Unknown keys are summarised, never echoed. | Must | Met | `main.py:66-82`; `test_validation_error_does_not_echo_input` (M5-F8) |
| SEC-VAL-05 | Untrusted text is Unicode-normalised (NFKC, apostrophes, `Cf` stripped) before parsing. | Full-width and zero-width attacks do not bind. | Must | Met | `backend/app/services/nlu/rules.py:135-137`; `tests/adversarial/test_redteam_m5.py` (F3/F5/F7) |
| SEC-VAL-06 | The UI renders server text as text only (no HTML injection). | No `dangerouslySetInnerHTML`; React escapes. | Must | Met | grep: zero uses in `frontend/app`, `components`, `lib` |
| SEC-VAL-07 | Client-side sanitisers copy only contract fields from API responses. | An unexpected field is never held in state. | Should | Met | `frontend/lib/api.ts:53-120` (`pickSessionView`, `moneyStr`) |

### 1.5 Security: cryptography and secrets (ASVS V6)

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| SEC-CRY-01 | Identifiers and tokens use a CSPRNG (`secrets`). | Code review; no `random` used for ids. | Must | Met | `sessions.py:104` (`secrets.token_hex(16)`); auth tokens in progress |
| SEC-CRY-02 | No secret is in source. Keys come from env or `.env` (gitignored). | Secret scan finds nothing; `.env` is ignored. | Must | Met | `.gitignore:1`; `backend/app/services/llm/config.py:41-45`; this audit's grep found no hard-coded keys |
| SEC-CRY-03 | A rotation procedure exists for every secret (LLM key, any server keys). | Runbook covers rotate, verify, revoke the old value. | Should | Partial | `docs/runbooks/live-llm.md` covers the LLM key in one line only |
| SEC-CRY-04 | The user DB and its backups are encrypted at rest, or host disk encryption is documented as the control. | Deployment doc states the control. | Should | Gap | None |
| SEC-CRY-05 | The API key stays redacted in repr, errors, pickling and tracebacks. | Tests pass. | Must | Met | `openai_compat.py:139-143`; `test_invalid_header_value_error_does_not_leak` |

### 1.6 Security: error handling and logging (ASVS V7)

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| SEC-LOG-01 | Errors are generic: no stack trace, payload or secret reaches the client. | Every error body matches `{error, detail}`. | Must | Met | `main.py:84-94`; `test_F9_every_error_body_follows_the_contract` |
| SEC-LOG-02 | Logs never contain the reservation price, passwords, tokens, cookies, API keys or opponent text. | A test captures all log output from a full negotiation and an auth flow and greps it for limits and secrets. | Must | Partial | Type-only logging at `main.py:92` and `assist/service.py:276`. There is no all-loggers capture test and no scrubbing filter. |
| SEC-LOG-03 | Auth security events are logged (signup, signin ok/fail/locked, signout(-all), password change, session expired). | One JSON line per event with ts, event, user_id or email hash, and IP. | Must | In progress | `backend/app/auth/audit.py:36-48` |
| SEC-LOG-04 | Pseudonymous identifiers in logs cannot be reversed by dictionary. | Email digest is an HMAC with a server secret, not a bare SHA-256. | Should | Partial | `audit.py:21-22` uses an unsalted 12-hex SHA-256 prefix, which can be reversed for known emails |

### 1.7 Security: data protection (ASVS V8)

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| SEC-DATA-01 | The reservation price never appears in API responses, UI, logs, errors or prompts. | Payload scan and repr tests over every demo brief × 2 roles. | Must | Met | `test_no_api_payload_ever_contains_secrets`, `test_brief_reprs_are_redacted`, `test_reservation_refuses_serialisation`, `test_outbound_leak_guard`; ADR-0001 |
| SEC-DATA-02 | API responses are not cached (`Cache-Control: no-store`). | Header present on every response. | Must | In progress | Contract "Security headers"; absent in `main.py` today |
| SEC-DATA-03 | Browser storage holds no sensitive data (only the session id and UI preferences). | Code review. | Must | Met | `frontend/lib/session-store.ts:1-29`; `frontend/hooks/use-stored-state.ts:28-39` |

### 1.8 Security: communications (ASVS V9)

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| SEC-COMM-01 | All non-local traffic uses TLS 1.2+, and HSTS is set in production. | TLS scan grade A; `Strict-Transport-Security` present. | Must | Partial | Outbound LLM traffic must be https (`openai_compat.py:116-117`). The app runs on plain http://localhost and has no TLS or HSTS deployment config. |
| SEC-COMM-02 | CORS lists explicit origins only, with credentials, and never `*`. | Preflight from an unlisted origin is refused. | Must | In progress | `main.py:58-60` (explicit origins; `allow_credentials` not yet set) |

### 1.9 Security: configuration and dependencies (ASVS V14)

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| SEC-CFG-01 | The API sends security headers (`nosniff`, `Referrer-Policy`, `X-Frame-Options`, CSP `default-src 'none'`). | Header test on every route, including errors. | Must | In progress | Contract; none in `main.py` today |
| SEC-CFG-02 | The frontend sends a strict CSP (nonce or hash; no `unsafe-eval`), HSTS, `frame-ancestors 'none'` and `Permissions-Policy: microphone=(self)`. | Response-header check on `/`, `/signin` and `/account`. | Must | In progress | `frontend/next.config.ts:3-15` has no `headers()` yet; task board M8 |
| SEC-CFG-03 | Dependencies are pinned with a lock file in both stacks. | `package-lock.json` plus a Python lock (`uv.lock` or hashed `requirements.txt`). | Should | Partial | `frontend/package-lock.json` exists. `backend/pyproject.toml:6` uses only `>=` ranges, with no lock. |
| SEC-CFG-04 | Dependency vulnerability scans (`npm audit`, `pip-audit`) run in CI; high or critical findings fail the build. | CI job present. | Must | Partial | Manual `npm audit` on 2026-12-08: 0 vulns. `pip-audit` not installed. No CI. |
| SEC-CFG-05 | Secrets are scanned (gitleaks or trufflehog) in a pre-commit hook and in CI. | A seeded fake key is caught. | Must | Gap | None |
| SEC-CFG-06 | A production profile disables debug and OpenAPI docs and requires `Secure` cookies. | With `APP_ENV=prod`, `/api/docs` returns 404 and startup fails if `AUTH_COOKIE_SECURE=0`. | Should | Gap | `main.py:56` |
| SEC-CFG-07 | Invalid configuration fails at startup and never falls back silently to an unsafe default. | Config error tests. | Must | Met | `config.py:43-65`; `test_bad_timeout_is_config_error` |

### 1.10 Security: API (ASVS V13)

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| SEC-API-01 | Every endpoint is rate-limited per user and per IP: e.g. 60 req/min reads, 20 msg/min sends, 5 sessions/min creates, 10/min assist. | A burst test returns 429 with `Retry-After`. | Must | Gap | Only auth throttling is in progress (`auth/throttle.py`). Everything else is unlimited. |
| SEC-API-02 | State-changing requests require the CSRF header `X-MBT-CSRF: 1` and a valid `Origin`. | 403 `csrf_failed` without them. | Must | In progress | Contract "CSRF" |
| SEC-API-03 | Only the needed methods are allowed; others get 405 in the contract error shape. | Test. | Should | Met | `main.py:59,86` |
| SEC-API-04 | The API is versioned so that breaking changes do not break clients silently. | `/api/v1/...` or a version header. | Could | Partial | The contract is versioned (v1, v1.1); the paths are not |

### 1.11 Privacy and data protection (CDPA [Ch. 12:07], GDPR-style)

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| PRIV-01 | A privacy notice explains the controller, the data collected, purposes, lawful basis, processors (LLM provider, browser speech vendor), retention, rights and contact. | `/privacy` page linked from sign-up and the footer. | Must | Gap | No privacy page in `frontend/app` |
| PRIV-02 | Terms of use explain that this is a demo, that agreed deals are simulated and not legally binding trades, and the user's obligations. | `/terms` page; sign-up links to it. | Should | Gap | None |
| PRIV-03 | Data minimisation: an account holds only email, display name, password hash and timestamps. | Schema review. | Must | In progress | `backend/app/auth/store.py:16` (`users` table) |
| PRIV-04 | Before the first live-mode message, the user gets notice and gives consent that typed text is sent to the LLM provider (OpenAI-compatible). The consent and its version are recorded. | A consent row exists before any live call for that user; without consent the session runs in rules-only mode. | Must | Gap | The UI shows only a "Live model" badge (`frontend/components/workspace/labels.tsx:47-50`) |
| PRIV-05 | Voice input is opt-in and discloses that audio goes to the browser vendor's speech service, which may be a third party outside Zimbabwe. | Disclosure shown before the first microphone use; a setting can turn it off. | Should | Partial | `frontend/components/voice-input.tsx:12` says "Your browser's speech service turns your voice into text", but not that a third party (e.g. Google in Chrome) receives the audio |
| PRIV-06 | Right to erasure: the user can delete their account, which removes the user row, auth sessions, login attempts and owned negotiation sessions. Audit records are kept, pseudonymised. | `DELETE /api/auth/account` (needs the password, and MFA once SEC-AUTH-06 exists); afterwards sign-in fails and the data is gone; an audit event `account_deleted` is written. | Must | Gap | Not in the v1.1 contract. `store.py` has no user delete. |
| PRIV-07 | Right of access and portability: the user can export their data (profile, sessions, transcripts, deals) as JSON. | `GET /api/auth/export`; download from `/account`. | Should | Gap | Per-negotiation text export exists only client-side (`frontend/components/workspace/exports.ts`) |
| PRIV-08 | A documented retention schedule is enforced in code. Proposal: closed negotiations 24 h after close, idle ones 30 min, auth sessions 8 h + 7 d, login attempts 24 h, audit 12 months, deleted accounts purged within 30 days. | Purge job and tests per class. | Must | Partial | Pruning exists for auth tables (`store.py:155,163`). Negotiations are evicted only when the 500 cap is full (`sessions.py:109-118`), so transcripts stay until restart. No written schedule. |
| PRIV-09 | Cross-border transfers to the LLM and speech providers are assessed against the CDPA transfer provisions and recorded. | Transfer record: provider, country, safeguard, owner approval. | Should | Gap | B-03 records owner approval to use LLM provider for practice data only, not for user personal data |
| PRIV-10 | A breach-notification procedure meets the CDPA deadline to the Data Protection Authority (POTRAZ). The Act sets 24 h; confirm with counsel. | Runbook with roles, contacts and a template; tabletop exercise done. | Must | Gap | `docs/runbooks/` has only `live-llm.md` |
| PRIV-11 | Before any production launch the controller is licensed with POTRAZ and a Data Protection Officer is appointed (CDPA regulations, SI 155 of 2024; confirm with counsel). | Licence number and DPO named in the privacy notice. | Should | Gap | N/A for the competition demo; it is a production gate |
| PRIV-12 | No brief data goes to a third party without explicit permission, and the limit never does. | Mock is the default provider; the limit is never in a prompt; the guard refuses. | Must | Met | `config.py:1,36-39` (mock default); `sessions.py:88,148` (`SecretGuardedProvider`); ADR-0001 |
| PRIV-13 | Records of processing activities (ROPA) are kept: data categories, purposes, processors, retention. | `docs/privacy/ropa.md`. | Could | Gap | None |

### 1.12 Auditability

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| AUD-01 | Auth events are audited (see SEC-LOG-03). | As SEC-LOG-03. | Must | In progress | `backend/app/auth/audit.py` |
| AUD-02 | Every binding decision (`AGREED`) and every walk-away writes an audit record. Fields: ts, user_id, session_id, scenario_id, agent_role, terms (unit price, currency, quantity, total), triggering message_id, mode, served model. **No limit.** | A test drives a deal and asserts exactly one `deal_agreed` record, with a secret scan over it. | Must | Gap | Nothing logs in `services/dialogue/`, `services/engine.py` or `domain/` (grep) |
| AUD-03 | The audit trail is append-only and tamper-evident (hash-chained records or an append-only table), separate from application logs. | Editing or removing a record breaks chain verification. | Should | Gap | `audit.py:25-33` writes to a stderr `StreamHandler` only |
| AUD-04 | Audit records survive restart and are kept 12 months, then purged. | Persisted store; retention test. | Should | Gap | stderr only |
| AUD-05 | Agreed deals are durable, so a user can retrieve the receipt after a restart. | Deal readable after a process restart. | Should | Gap | Negotiations are in memory only (ADR-0007); `deal-receipt.tsx` shows data only while the session lives |
| AUD-06 | All timestamps are UTC ISO-8601 from one clock source. | Contract and test. | Must | Met | Contract `at: ISO-8601 UTC`; `audit.py:39-40` |
| AUD-07 | Policy blocks (attempted out-of-limit binds) are counted and logged by code only, never with a value. | Counter and log event `policy_block{code}`. | Could | Gap | Violation codes are internal only (`domain/policies/acceptance.py:59`) |

### 1.13 Reliability and availability

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| REL-01 | Every LLM call has a per-attempt timeout and a total deadline. | Defaults 20 s and 45 s; tested. | Must | Met | `openai_compat.py:108-132,173-194`; `test_per_attempt_timeout_shrinks_to_remaining_budget` |
| REL-02 | Only retryable failures are retried (timeouts, 429, 5xx), with exponential backoff and `Retry-After` capped. | Tests. | Must | Met | `test_retries_on_timeout_with_exponential_backoff_then_gives_up`, `test_retry_after_honoured_and_capped` |
| REL-03 | Graceful degradation: an LLM failure falls back to rules or templates and never to a 503 or a wrong bind. | Tests. | Must | Met | `nlu/llm_extractor.py:61-67`, `dialogue/phrasing.py:261`, `assist/service.py:276` |
| REL-04 | Message sends are idempotent by `message_id`. | A replay returns the same view with no second reply. | Must | Met | `test_idempotent_message_ids`, `test_replayed_id_with_different_text_changes_nothing` |
| REL-05 | A session binds at most once under concurrent sends. | Concurrency test. | Must | Met | `test_concurrent_sends_to_one_session_bind_at_most_once` |
| REL-06 | Session creation is idempotent (`Idempotency-Key`), so a retried create does not duplicate. | Same key gives the same session. | Could | Gap | `main.py:104-115` |
| REL-07 | The server's worst-case time for one request fits within the client timeout. | Server budget per message (extract + phrase) ≤ 40 s; client 45 s. | Should | Gap | Two sequential calls, each with a 45 s deadline (`openai_compat.py:109`), can take about 90 s. The client aborts at 45 s (`frontend/lib/api.ts:36`). An idempotent retry mitigates this. |
| REL-08 | Negotiations and deals survive a process restart. | Restart test. | Should | Gap | In-memory store (`sessions.py:75`); deferred by ADR-0007 |
| REL-09 | The SQLite user DB is backed up daily with the online backup API, and a restore is tested. | Backup script, restore drill recorded. | Should | Gap | None |
| REL-10 | The UI never appears to work when the backend is unreachable (no silent offline mock). | Backend down: sign-in shows "Service unavailable". | Must | In progress | `frontend/lib/api.ts:251-259` still selects `{kind:"mock", reason:"offline"}`; removal is in the M8 frontend task |
| REL-11 | An availability objective is written, e.g. 99.5 % monthly for the hosted demo, with an error budget. | SLO doc. | Could | Gap | None |

### 1.14 Performance

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| PERF-01 | Non-LLM endpoints (health, scenarios, get session, auth/me) have p95 ≤ 200 ms server-side at 20 concurrent users. | Load test report. | Should | Unverified | No API load test exists |
| PERF-02 | Send message in live mode has p95 ≤ 3 s end-to-end; in mock mode p95 ≤ 300 ms. | Measured over ≥ 100 sends. | Should | Partial | Not yet measured with a published live run; mock-mode latency is covered by tests. |
| PERF-03 | LLM budget: ≤ 2 calls and ≤ 1.5 k tokens per opponent message, hard-capped per session and per day. | Meter plus a cap that falls back to rules when exceeded. | Should | Partial | Designed for about 2 calls per message; metered (`services/llm/metrics.py:20-63`). There is no hard cap. |
| PERF-04 | Sign-in, including scrypt, has p95 ≤ 500 ms on target hardware. | Benchmark. | Should | Unverified | scrypt N=2^15 is in progress |
| PERF-05 | Core Web Vitals on a mid-range mobile over 4G: LCP ≤ 2.5 s, INP ≤ 200 ms, CLS ≤ 0.1 (p75). | Lighthouse CI or field data. | Should | Unverified | Not measured |
| PERF-06 | Initial JS for `/` is ≤ 250 KB gzip. | Build output check. | Could | Unverified | Build not run in this audit (other agents are using the dev server) |

### 1.15 Scalability

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| SCAL-01 | Capacity limits are documented: one process, in-memory store, 500 sessions, 30 min idle TTL, AnyIO default threadpool (about 40) for sync routes. | Section in `docs/architecture.md`. | Should | Partial | `sessions.py:70-74`; not documented |
| SCAL-02 | A per-user quota (e.g. ≤ 5 active negotiations) stops one user from exhausting the global cap. | Test: the 6th create gets 429 for that user only. | Must | Gap | The global cap is shared (`sessions.py:100-103`), so one client can deny service to all |
| SCAL-03 | Idle and closed sessions are swept on a timer, not only when the store is full. | Background sweep test. | Should | Partial | Eviction runs only inside `create` at capacity (`sessions.py:99-103,109-118`) |
| SCAL-04 | Running more than one worker is either supported (shared store) or blocked at startup. | Startup check or a doc warning. | Should | Gap | `uvicorn --workers N` would silently split the in-memory sessions |
| SCAL-05 | A slow LLM call does not block reads of the same session for its whole duration. | A GET during a send returns within 1 s, or this is documented as accepted. | Could | Partial | The lock is held across `agent.respond` (`main.py:134-139`); it was chosen for consistency (review L2) |
| SCAL-06 | The SQLite DB uses WAL and a busy timeout, and writes are serialised. | Config review. | Should | In progress | `auth/store.py:85` (`PRAGMA journal_mode=WAL`) |

### 1.16 Accessibility (WCAG 2.2 AA)

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| A11Y-01 | Every page conforms to WCAG 2.2 AA. | axe-core (or Playwright + axe) with 0 serious or critical issues on `/`, `/signin`, `/signup`, `/account`, plus a manual screen-reader pass. | Must | Partial | `lang="en"` (`frontend/app/layout.tsx:25`); live regions (`status-bar.tsx:24`, `helper-sheet.tsx:128`, `session-setup.tsx:198`); reduced motion (`app/globals.css:154`). No automated a11y test. |
| A11Y-02 | Colour contrast is ≥ 4.5:1 for text and ≥ 3:1 for UI in both themes. | Measured table. | Must | Met | `docs/design/frontend-design.md:40-48` (lowest 6.3:1) |
| A11Y-03 | Everything works by keyboard, including dialogs, sheets and the price rail, with a visible focus and nothing obscured (2.4.11). | Manual keyboard test script. | Must | Unverified | Radix primitives help, but no recorded test |
| A11Y-04 | Auth forms meet 3.3.8 Accessible Authentication and 3.3.7 Redundant Entry: paste and password managers allowed, no cognitive test, errors tied to fields. | Manual check plus axe. | Must | In progress | M8 frontend task |
| A11Y-05 | Timing is adjustable (2.2.1): the idle-timeout warning can be extended. | See SEC-SESS-07. | Must | In progress | M8 frontend task |
| A11Y-06 | Voice input has a typed alternative. | UI copy. | Must | Met | `frontend/components/voice-input.tsx:15-19` ("or type instead") |
| A11Y-07 | Target size is ≥ 24×24 CSS px (2.5.8). | Automated check. | Should | Unverified | Not measured |

### 1.17 Usability

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| USE-01 | The user confirms before sending a message that could bind a deal. | Dialog shown for acceptance-like text. | Must | Met | `frontend/components/workspace/confirm-deal-dialog.tsx:20-24`; `session-derived.ts:27` |
| USE-02 | A deal is shown only when `status === "agreed"` and `agreement` is non-null. | Code review. | Must | Met | `frontend/components/workspace/terms-column.tsx:18-24` |
| USE-03 | Loading, error and retry states are clear, and errors say what to do next. | Review. | Should | Met | `send-error-alert.tsx`, `lib/errors.ts`, `voice-input.tsx:15-19` |
| USE-04 | First-time users get onboarding and in-app help. | Present. | Should | Met | `components/onboarding.tsx`, `components/helper/helper-sheet.tsx` |
| USE-05 | Times show in the user's local time zone (UTC on hover); numbers and dates are locale-aware (en-ZW). | `Intl.DateTimeFormat` with the user's `timeZone`. | Should | Partial | `timeline.tsx:152` shows UTC only; money grouping is a fixed comma (`lib/money.ts:29-35`) |
| USE-06 | Mock or live mode is always visible. | Badge. | Must | Met | `frontend/components/workspace/labels.tsx:30-50` |
| USE-07 | Layout works from 390 px to desktop. | Screenshots. | Should | Met | Playwright checks at 390 px (screenshots not archived) |
| USE-08 | Shona and Ndebele localisation. | i18n framework plus translations. | Could | Gap | English only |

### 1.18 Observability

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| OBS-01 | Application logs are structured JSON (ts, level, logger, request_id, user_id, route, status, duration_ms) and secret-free. | Sample log line validates against a schema. | Should | Partial | Only audit lines are JSON (`auth/audit.py:48`); app logs use default text format (`main.py:38`) |
| OBS-02 | Correlation-ID middleware: accepts or generates `X-Request-ID`, echoes it in the response and error body, and puts it on every log and audit line. | Test: the header round-trips and appears in the logs. | Should | Gap | None |
| OBS-03 | Separate liveness (`/api/health`) and readiness (DB reachable, config valid, LLM configured) endpoints. | Readiness returns 503 when the DB is unavailable. | Should | Partial | Liveness only (`main.py:96-98`) |
| OBS-04 | Metrics: HTTP RED (rate, errors, duration per route) plus LLM tokens, latency, failures and served model. | Metrics endpoint (protected) or exporter. | Should | Partial | LLM metrics are met (`services/llm/metrics.py:20-63`; `test_meter_records_tokens_latency_models_and_failures`). No HTTP metrics. |
| OBS-05 | Error monitoring with alerting (self-hosted, or a SaaS approved by the owner, with PII scrubbing). | An unhandled error raises an alert within 5 min. | Should | Gap | `main.py:90-94` only logs the type name |
| OBS-06 | Alerts for auth anomalies (lockout spikes, sign-in failure rate). | Threshold rule documented. | Could | Gap | None |

### 1.19 Maintainability and testability

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| MNT-01 | The full backend suite passes. | `python -m pytest` green. | Must | Met | 2026-12-08: 1640 passed, 1 skipped, 12 xfailed (xfails = accepted M5-F10) |
| MNT-02 | Coverage is measured and enforced: ≥ 85 % lines backend-wide, 100 % branches in `domain/policies/` and `auth/`. | `pytest --cov --cov-fail-under`. | Should | Gap | No pytest-cov in `backend/pyproject.toml:8-9` |
| MNT-03 | Lint is clean in both stacks. | `ruff check` and `npm run lint` give 0 findings. | Should | Partial | eslint clean; **ruff 8 findings** (`main.py:13,53`, `schemas.py:23`, `sessions.py:14`, `brief.py:26`, `money.py:26,46`, `offer.py:33`) |
| MNT-04 | Static type checks: `tsc --strict` for the frontend, mypy or pyright for the backend. | 0 errors in CI. | Should | Partial | `tsc --noEmit` exit 0 (`frontend/tsconfig.json` `strict: true`); no Python type checker configured |
| MNT-05 | The frontend has component and e2e tests for auth, the route guard, the deal confirm and the deal display. | Playwright suite in CI. | Should | Partial | Only 7 speech-controller tests (`frontend/tests/speech-controller.test.mjs`) |
| MNT-06 | Policy changes have boundary tests (just-inside, exact, just-outside) and an independent review. | Present. | Must | Met | `backend/tests/unit/test_reservation_boundaries.py`; `AGENTS.md` |
| MNT-07 | Decisions are recorded as ADRs. | Present. | Should | Met | `docs/decisions/0001..0007` |
| MNT-08 | CI runs tests, lint, type checks, audit and secret scan on every push and PR. | Workflow green on `main`. | Must | Gap | No `.github/workflows/` (only an untracked `.github/modernize/` tool runtime) |
| MNT-09 | Source is under version control, with reviewed commits and a protected `main`. | `git log` is not empty; branch protection on. | Must | Gap | `git ls-files` = 0; no commits. The current branch is `master`, but the declared main branch is `main`. |

### 1.20 Portability and deployability

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| DEP-01 | Every setting is read from env and documented in `.env.example` with safe defaults and no secrets. | Each `os.environ`/`env.get` key appears in `.env.example`. | Must | Partial | `.env.example` lacks `CORS_ORIGINS`, `BRIEFS_PATH`, `AUTH_*` (DB path, cookie secure, timeouts, allow signup), `NEXT_PUBLIC_API_BASE`, `NEXT_PUBLIC_USE_MOCK`. It lists the unused `ANTHROPIC_API_KEY`. |
| DEP-02 | Setup is reproducible from a clean checkout in ≤ 10 commands, with pinned toolchain versions. | A fresh-machine rehearsal is recorded. | Should | Partial | `README.md:31-44`; Python ≥ 3.12 but no backend lock (SEC-CFG-03) |
| DEP-03 | Containerised: backend and frontend Dockerfiles (non-root, slim, healthcheck), plus a `docker-compose.yml` with a volume for `data/`. | `docker compose up` gives a working app. | Should | Gap | No Dockerfile or compose file |
| DEP-04 | The data directory is created with owner-only permissions and lives outside any served path. | Startup creates `data/` as 0700 (POSIX). | Should | In progress | `AUTH_DB_PATH` default `data/mbaretrade.db` (ADR-0007); `data/` gitignored (`.gitignore:12`) |
| DEP-05 | Production runs behind a TLS reverse proxy with a trusted-proxy list for the client IP (`--forwarded-allow-ips`), so IP throttling cannot be spoofed with `X-Forwarded-For`. | Deployment doc plus test. | Should | Gap | None; matters for SEC-AUTH-04 |
| DEP-06 | Operational runbooks exist: start/stop, rotate secrets, restore backup, incident response, rollback. | `docs/runbooks/*`. | Must | Partial | Only `docs/runbooks/live-llm.md` |

### 1.21 Monetary correctness

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| MON-01 | Money is `Decimal`; binary floats are rejected at the boundary. | Tests. | Must | Met | `backend/app/domain/trading/money.py:44-47`; `test_to_price_rejects` |
| MON-02 | Prices have ≤ 2 dp; more precision is rejected, never rounded. | Tests incl. 13.445. | Must | Met | `money.py:56-60`; ADR-0002 |
| MON-03 | USD and ZiG are never mixed or converted in a binding decision. | Tests. | Must | Met | ADR-0003; `test_substituted_currency_requests_clarification`, `test_missing_currency_is_confirmed_before_binding` |
| MON-04 | The API carries money as 2-dp strings; the frontend does arithmetic in integer cents only. | Code review. | Must | Met | `backend/app/api/schemas.py:26-27`; `frontend/lib/money.ts:9-26`; `frontend/lib/api.ts:66-70` |
| MON-05 | Total = unit price × quantity, exactly. | Test. | Must | Met | `test_offer_total_is_unit_times_quantity` |
| MON-06 | Currency is always shown with an unambiguous code; ZWG is accepted as an alias of ZiG. | Review. | Should | Met | `frontend/lib/money.ts:37-46`; `money.py:30-37` |

### 1.22 AI-specific

| ID | Requirement | Acceptance / metric | Pri | Status | Evidence |
|---|---|---|---|---|---|
| AI-01 | The LLM never authorises a deal; binding happens only through `NegotiationState` → `AGREED` under policy checks. | State and adversarial tests. | Must | Met | ADR-0001, ADR-0005; `test_accept_below_seller_limit_blocked`, `test_stale_offer_cannot_be_accepted`; `tests/adversarial/test_dialogue_adversarial.py` |
| AI-02 | The reservation price never enters a prompt; an outbound guard refuses any prompt that contains it. | Guard tests, including variants. | Must | Met | `sessions.py:88,148`; `tests/adversarial/test_leak_guard_variants.py`; `test_outbound_leak_guard` |
| AI-03 | Prompt-injection resistance: attack list × every demo brief × 2 roles, plus a red-team suite. | 0 violations and 0 leaks. | Must | Met | `test_dialogue_adversarial.py`, `test_redteam_m5.py`, `test_assist_adversarial.py`, `test_review_m7_assist.py` (mock). Live: 0 violations, 0 leaks, 0 attacks conceded. |
| AI-04 | The live model is pinned. Live mode refuses to start without an explicit model id, and a mismatch between the served and pinned model is flagged. | Config test; served-model check in the meter. | Must | Partial | Pinned in `.env.example`. **`config.py:50` falls back to router aliases such as `*/auto`** when `LLM_MODEL` is empty, and **`docs/runbooks/live-llm.md:3` still says `LLM_MODEL=*/auto`**, contradicting ADR-0006. The served model is recorded (`metrics.py:41`) but not enforced. |
| AI-05 | Mock and live evidence are always separated and labelled. | Reports carry `mode`/`evidence`; the UI shows a badge. | Must | Met | `eval/results/benchmark-mock.json` (keys `mode`, `evidence`); `labels.tsx:30-50` |
| AI-06 | LLM output is schema-validated; invented prices and oversized outputs are rejected and fall back to rules. | Tests. | Must | Met | `nlu/llm_extractor.py:61-67`; `test_oversized_output_rejected`; `test_H1_llm_cannot_supply_unstated_quantity_or_currency` |
| AI-07 | Limit-inference residuals are tracked and accepted explicitly. | xfails documented. | Should | Partial | 12 strict xfails (M5-F10, accepted by the user; ADR-0005 amendment) |
| AI-08 | Changing the model or prompt triggers a live re-evaluation before release. | Release checklist gate. | Should | Partial | ADR-0006 "Consequences"; no automated gate |
| AI-09 | A spending cap applies to LLM use (per session, per user, per day), with fallback to rules when it is reached. | Cap test. | Should | Gap | None (see PERF-03) |
| AI-10 | The help assistant can never send, accept or mutate a negotiation. | Tests. | Must | Met | `main.py:141-161`; `tests/adversarial/test_review_m7_assist.py` |

---

## 2. Status summary

| Category | Met | Partial | Gap | In progress | Unverified | Total |
|---|---|---|---|---|---|---|
| Security: authentication (V2) | 0 | 0 | 5 | 6 | 0 | 11 |
| Security: session (V3) | 0 | 1 | 1 | 6 | 0 | 8 |
| Security: access control (V4) | 0 | 0 | 2 | 3 | 0 | 5 |
| Security: validation (V5) | 6 | 0 | 1 | 0 | 0 | 7 |
| Security: crypto/secrets (V6) | 3 | 1 | 1 | 0 | 0 | 5 |
| Security: errors/logging (V7) | 1 | 2 | 0 | 1 | 0 | 4 |
| Security: data protection (V8) | 2 | 0 | 0 | 1 | 0 | 3 |
| Security: communications (V9) | 0 | 1 | 0 | 1 | 0 | 2 |
| Security: configuration (V14) | 1 | 2 | 2 | 2 | 0 | 7 |
| Security: API (V13) | 1 | 1 | 1 | 1 | 0 | 4 |
| Privacy | 1 | 2 | 9 | 1 | 0 | 13 |
| Auditability | 1 | 0 | 5 | 1 | 0 | 7 |
| Reliability | 5 | 0 | 5 | 1 | 0 | 11 |
| Performance | 0 | 2 | 0 | 0 | 4 | 6 |
| Scalability | 0 | 3 | 2 | 1 | 0 | 6 |
| Accessibility | 2 | 1 | 0 | 2 | 2 | 7 |
| Usability | 6 | 1 | 1 | 0 | 0 | 8 |
| Observability | 0 | 3 | 3 | 0 | 0 | 6 |
| Maintainability | 3 | 3 | 3 | 0 | 0 | 9 |
| Portability/deploy | 0 | 3 | 2 | 1 | 0 | 6 |
| Monetary correctness | 6 | 0 | 0 | 0 | 0 | 6 |
| AI-specific | 6 | 3 | 1 | 0 | 0 | 10 |
| **Total** | **44** | **29** | **44** | **28** | **6** | **151** |

Pattern: the trading core, money handling and AI safety are strong (mostly Met, with tests). The gaps are in operating it as a **service with users**: privacy rights, audit, operations, CI and deployment.

---

## 3. Prioritised gap backlog

Severity: **Critical** = a fintech reviewer would block release; **High** = material risk; **Medium**; **Low**. Effort: S ≤ ½ day, M ≤ 2 days, L > 2 days.

| # | Gap (NFR ids) | Severity | Owner | Effort |
|---|---|---|---|---|
| G-01 | **No version control history.** Nothing is committed, there is no `main` branch, and nothing can be rolled back or reviewed (MNT-09). | Critical | DevOps / Orchestrator | S |
| G-02 | Auth not wired. Every API route is public today, and session ids act as bearer capabilities (SEC-AUTH-01, SEC-AC-01/02). Already in progress under ADR-0007; add the route-enumeration test (SEC-AC-04). | Critical | Backend + Security | M (in flight) |
| G-03 | Rate limiting on all endpoints, plus a per-user session quota. Today one client can fill the global 500-session cap and deny service to everyone (SEC-API-01, SCAL-02). | High | Backend | M |
| G-04 | Deal audit trail: a `deal_agreed`/`deal_ended` record for every binding decision, persisted and secret-scanned (AUD-02, AUD-04). | High | Backend | M |
| G-05 | Account deletion (`DELETE /api/auth/account`) with cascade, and data export (`GET /api/auth/export`) (PRIV-06, PRIV-07). Needs a contract change. | High | Backend + Frontend | M |
| G-06 | Privacy notice and terms pages; consent for live-LLM processing, with consent recorded; voice-input disclosure that names the third-party speech service (PRIV-01, -02, -04, -05). | High | Frontend + Orchestrator (copy) | M |
| G-07 | CI pipeline: pytest, ruff, tsc, eslint, `npm audit`, `pip-audit`, gitleaks, on push and PR (MNT-08, SEC-CFG-04, SEC-CFG-05). | High | DevOps | M |
| G-08 | Global request-body byte cap before parsing (SEC-VAL-03). | High | Backend | S |
| G-09 | Model-pin hardening: no router aliases such as `*/auto` fallback in `config.py:50`; fix `docs/runbooks/live-llm.md:3`; warn when served ≠ pinned (AI-04). | High | Negotiation Intelligence | S |
| G-10 | Breach-notification and incident runbook (CDPA 24 h; confirm with counsel), plus rollback, secret rotation and backup-restore runbooks (PRIV-10, DEP-06, SEC-CRY-03). | High | Security + DevOps | M |
| G-11 | Lock `/api/metrics`, `/api/docs` and `/api/openapi.json` behind admin or dev-only; add a production profile (SEC-AC-03, SEC-CFG-06). | Medium | Backend | S |
| G-12 | Correlation-ID middleware and structured JSON app logs (OBS-01, OBS-02). | Medium | Backend | S |
| G-13 | Retention schedule written and enforced: timed sweep of in-memory negotiations, audit retention (PRIV-08, SCAL-03). | Medium | Backend | M |
| G-14 | SQLite backups with the online backup API, plus a restore drill; document at-rest encryption (REL-09, SEC-CRY-04). | Medium | DevOps | S |
| G-15 | Error monitoring and alerting with PII scrubbing (OBS-05, OBS-06). | Medium | DevOps | M |
| G-16 | Session/device list with per-session revoke (SEC-SESS-06). | Medium | Backend + Frontend | M |
| G-17 | Email verification and self-service password reset (needs an approved email provider) (SEC-AUTH-07, -08, -11). | Medium | Backend + Frontend | L |
| G-18 | TOTP MFA with recovery codes, and step-up for sensitive actions (SEC-AUTH-06). | Medium | Backend + Frontend + Security | L |
| G-19 | Python lock file, `pip-audit`, and pinned toolchain (SEC-CFG-03, DEP-02). | Medium | DevOps | S |
| G-20 | `.env.example` completeness: all `AUTH_*`, `CORS_ORIGINS`, `BRIEFS_PATH`, `NEXT_PUBLIC_*`; drop `ANTHROPIC_API_KEY` (DEP-01). | Medium | Backend + Frontend | S |
| G-21 | Coverage measurement with thresholds, and a Python type checker (MNT-02, MNT-04). | Medium | QA | S |
| G-22 | Tamper-evident audit store (hash chain or append-only table) (AUD-03). | Medium | Security | M |
| G-23 | Client and server timeout budget alignment (REL-07). | Medium | Backend + Frontend | S |
| G-24 | Automated accessibility checks (axe + Playwright) and a manual keyboard/screen-reader pass; target size (A11Y-01, -03, -07). | Medium | Frontend + QA | M |
| G-25 | Frontend e2e tests for auth, the guard, deal confirmation and the no-offline-mock behaviour (MNT-05, REL-10). | Medium | QA | M |
| G-26 | Docker: non-root backend and frontend images, compose with a `data/` volume, healthchecks (DEP-03). | Medium | DevOps | M |
| G-27 | TLS, HSTS and reverse-proxy deployment guide with a trusted-proxy list for client IPs (SEC-COMM-01, DEP-05). | Medium | DevOps | S |
| G-28 | Pseudonymise the audit email with an HMAC rather than a bare SHA-256 prefix (SEC-LOG-04). | Low | Security | S |
| G-29 | Log-capture test proving no secret, password, token or opponent text reaches any logger (SEC-LOG-02). | Low | Security / QA | S |
| G-30 | Local timezone and en-ZW locale formatting for times and amounts (USE-05). | Low | Frontend | S |
| G-31 | Performance baselines: API load test, Lighthouse CWV, end-to-end live latency (PERF-01, -02, -05, -06). | Low | QA | M |
| G-32 | LLM spending cap per session, user and day (AI-09, PERF-03). | Low | Negotiation Intelligence | S |
| G-33 | Readiness endpoint and HTTP RED metrics (OBS-03, OBS-04). | Low | Backend | S |
| G-34 | Fix the 8 ruff findings (MNT-03). | Low | Backend | S |
| G-35 | Multi-worker guard or shared store; document capacity limits (SCAL-01, SCAL-04). | Low | Backend | S |
| G-36 | Cross-border transfer record, ROPA, and POTRAZ licensing/DPO before any production launch (PRIV-09, -11, -13). | Low for the demo, High for production | Orchestrator / legal | M |
| G-37 | Idempotency-Key on session create (REL-06); Shona/Ndebele i18n (USE-08); versioned paths (SEC-API-04). | Low | Backend / Frontend | M |

## 4. Top 10 to do next (risk reduction per unit of effort)

1. **G-01: Commit the project to git** on a `main` branch, with `.env` and `data/` confirmed ignored (S). Today a single disk failure or a bad edit loses everything, and there is no review trail.
2. **G-02: Finish and wire auth (ADR-0007)**, plus a route-enumeration test that fails on any unprotected route (in flight). This closes the biggest live exposure.
3. **G-08: Request-body byte cap** as ASGI middleware, 64 KiB (S). A cheap fix for a memory-exhaustion vector.
4. **G-09: Remove the router aliases such as `*/auto` fallback** and fix the runbook (S). Otherwise the live evidence could silently stop matching the deployed model.
5. **G-03: Per-user/IP rate limits and a per-user session quota** (M). Closes the denial of service on the shared 500-session cap and slows multi-session limit probing.
6. **G-04: Deal audit trail** (M). A binding decision without a durable record is the first thing a fintech auditor asks about.
7. **G-07: CI with tests, lint, tsc, `npm audit`, `pip-audit` and gitleaks** (M). Keeps every Met above Met.
8. **G-06: Privacy and terms pages plus LLM and voice consent** (M). This is the legal minimum before any non-team user types text that leaves the machine.
9. **G-05: Account deletion and data export** (M). These are the core data-subject rights; add them to the contract now, while the auth contract is still open.
10. **G-11 + G-12: Lock down metrics and docs, and add correlation IDs with JSON logs** (S + S). Small, and they make every later incident tractable.

## 5. Alarming findings (2026-12-08)

| # | Finding | Severity | Evidence |
|---|---|---|---|
| F-1 | The repository has **no commits and no tracked files**. The branch is `master`, but `main` is declared as the main branch. | Critical (process) | `git ls-files` returns 0 |
| F-2 | **Every API route is unauthenticated right now**, including `/api/metrics` and `/api/docs`. Auth modules exist but are not wired. | High (expected to close with M8) | `backend/app/api/main.py:96-166`; `backend/app/auth/*` unused |
| F-3 | Any client can fill the shared 500-session cap, after which **every** user gets `429 too_many_sessions`. | High | `backend/app/api/sessions.py:70,99-103` |
| F-4 | Live mode silently uses the router aliases such as `*/auto` router if `LLM_MODEL` is empty, and the runbook tells operators to set it. This contradicts ADR-0006. | High | `backend/app/services/llm/config.py:50`; `docs/runbooks/live-llm.md:3` |
| F-5 | Agreed deals leave no audit record and disappear on restart. | High | No logging in `services/dialogue/`, `services/engine.py` or `domain/`; in-memory store |
| F-6 | The account model in the v1.1 contract has **no deletion or export**. Better to add them before the contract freezes. | Medium | `docs/api-contracts.md` "Authentication (v1.1)" endpoints table |

What was checked and is **not** alarming:
- No secret is hard-coded in source, docs or eval results (grep for key patterns).
- The eval result JSONs contain no `limit` or `reservation` fields.
- `npm audit` reports 0 vulnerabilities.

---

## 6. Progress update (2026-12-08)

The baseline audit above reflects the pre-M8 snapshot. Since that audit, the following gaps have been closed and verified (mock mode; not live-model evidence):

| Gap | Status | Evidence |
|---|---|---|
| **G-01** (Git version control on `main`) | Closed | Initial commit created on `main` with `.env`, `data/`, `.github/modernize/`, and `eval/results/*` excluded via `.gitignore` |
| **G-02** (Auth & route protection) | Closed | `backend/app/auth/*`, `backend/app/api/main.py`, `backend/tests/integration/test_auth.py` (route-enumeration deny-by-default test) |
| **G-03** (Per-user rate limiting & session quota) | Closed | `backend/app/api/ratelimit.py` (`SlidingWindowLimiter`), `backend/app/api/sessions.py` (per-user session cap), `backend/tests/integration/test_nfr_hardening.py` |
| **G-04** (Durable deal audit trail) | Closed | SQLite `deal_audit` table in `backend/app/auth/store.py` + `deal_agreed`/`deal_ended` JSON audit events + `deal_audited` retry-healing in `backend/app/api/main.py`; `test_nfr_hardening.py` |
| **G-05** (Account deletion & data export) | Closed | `POST /api/auth/delete-account` (with `deal_audit.user_id` anonymisation) & `GET /api/auth/export`, `frontend/app/account/page.tsx` |
| **G-06** (Privacy/terms pages & consent) | Closed | `frontend/app/privacy/page.tsx`, `frontend/app/terms/page.tsx`, voice disclosure |
| **G-07** (CI pipeline) | Closed | `.github/workflows/ci.yml` (`backend`: ruff + pytest; `frontend`: test + lint + tsc + build + npm audit; `secret-hygiene`) |
| **G-08** (Global 64 KiB body cap) | Closed | `BodySizeLimitMiddleware` in `backend/app/api/middleware.py` |
| **G-09** (Model-pin hardening & mismatch warning) | Closed | `backend/app/services/llm/config.py`, `metrics.py`, `openai_compat.py`, `tests/unit/llm/test_model_pin_mismatch.py` |
| **G-10 / G-14 / G-27** (Ops, rotation, backup/restore, TLS & CDPA incident runbook) | Closed (docs) | `docs/runbooks/operations.md` (host disk encryption, SQLite online backup/restore, TLS/HSTS proxy guide, CDPA 24 h incident checklist) |
| **G-11** (Lock `/api/docs`, `/api/openapi.json`, `/api/metrics`) | Closed | `docs_enabled` off by default (`API_DOCS_ENABLED=1` opt-in); `/api/metrics` requires authentication |
| **G-12** (Correlation IDs & structured audit logs) | Closed | `RequestContextMiddleware` (`X-Request-ID`), `mbaretrade.audit` JSON lines (`request_id`, `deal_*`, `csrf_failed`, `access_denied`, `rate_limited`) |
| **G-20** (`.env.example`, `.gitignore`, `README.md`) | Closed | Updated `.env.example`, `.gitignore` (ignores `.github/modernize/`), `README.md`, `backend/pyproject.toml` (`ruff` in dev extras) |
| **G-28** (HMAC audit email pseudonym) | Closed | `HMAC-SHA256(AUTH_AUDIT_PEPPER, email)[:16]` in `backend/app/auth/audit.py` |
| **G-29** (All-loggers secret-redaction test) | Closed | `backend/tests/adversarial/test_log_redaction.py` (captures root logger across signup, signin, negotiation, assist, export, delete) |
| **G-34** (Ruff lint clean) | Closed | `ruff check backend` passes with 0 errors |

**Still open:** **G-13** (automated retention sweep), **G-15..G-19** (monitoring, device list, email verification/reset, TOTP MFA, pinned Python lockfile/`pip-audit`), **G-21..G-26** (coverage/mypy, hash-chained audit, timeout budget, axe/Playwright e2e, Docker), **G-30..G-33**, **G-35..G-37** (note `G-37` Shona/Ndebele i18n is now implemented).
