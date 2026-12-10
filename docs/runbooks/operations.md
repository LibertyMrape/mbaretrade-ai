# Runbook: operations & incident response

Scope: running MbareTrade AI safely, rotating secrets, backing up and restoring the SQLite user store, deploying behind TLS, and handling security incidents. See also `docs/runbooks/live-llm.md` for live LLM checks and `docs/api-contracts.md` for auth/API behaviour.

---

## 1. Start & stop

### Key environment variables

Copy `.env.example` to `.env` (gitignored; never commit `.env` or put secrets in `NEXT_PUBLIC_*`).

| Variable | Required | Notes |
|---|---|---|
| `LLM_PROVIDER` | No (`mock`) | `mock` (rules/templates, no network) or `openai` (live). |
| `LLM_API_KEY` | Live mode only | Provider API key. Never log, commit, or share. |
| `LLM_BASE_URL` | No | Default `https://api.openai.com/v1` (must be `https://`). |
| `LLM_MODEL` | Live mode only | Must be a pinned model ID per ADR-0006 (e.g. `gpt-4o-mini`); router aliases such as `*/auto` is refused. |
| `BRIEFS_PATH` | No | Default `<repo>/practice_briefs.json`. |
| `AUTH_DB_PATH` | No | SQLite user DB path; default `<repo>/data/mbaretrade.db`. |
| `AUTH_COOKIE_SECURE` | No (`1`) | Keep `1` in production; `0` only for plain-HTTP non-localhost dev. |
| `AUTH_AUDIT_PEPPER` | Recommended | Long random secret for `email_id` HMAC in `mbaretrade.audit`. |
| `AUTH_ALLOW_SIGNUP` | No (`1`) | Set `0` to freeze self-service registration (e.g. during abuse). |
| `API_DOCS_ENABLED` | No (`0`) | Keep `0` in production (`/api/docs` and `/api/openapi.json` return 404). |
| `CORS_ORIGINS` | Prod: yes | Comma-separated explicit origins (e.g. `https://app.example.com`); `*` is stripped. |
| `RATE_LIMIT_SESSIONS_PER_MIN` | No (`60`) | Per-user `POST /api/sessions` requests per minute (`1..100000`). |
| `RATE_LIMIT_MESSAGES_PER_MIN` | No (`120`) | Per-user `POST /api/sessions/{id}/messages` requests per minute (`1..100000`). |
| `RATE_LIMIT_ASSIST_PER_MIN` | No (`60`) | Per-user `POST /api/assist` requests per minute (`1..100000`). |
| `NEXT_PUBLIC_API_BASE` | Frontend | Backend origin (e.g. `https://api.example.com` or `http://localhost:8000`). |
| `NEXT_PUBLIC_USE_MOCK` | Frontend | Keep `0` in production (`1` enables the insecure in-browser demo mock). |

### Backend (`uvicorn`)

> **Single-worker constraint:** `SessionStore` and the concurrent sign-in throttle lock are process-local. Always run with `--workers 1` until a shared store is introduced.

```bash
# Local development
cd backend
python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000

# Production (behind a trusted TLS reverse proxy)
cd backend
python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000 \
  --workers 1 --proxy-headers --forwarded-allow-ips=<proxy-ip>
```

- **Health check:** `GET /api/health` returns `{"ok": true, "mode": "mock" | "live"}`.
- **Stop:** send `SIGTERM` or `SIGINT` (Ctrl+C). Active in-memory negotiations are discarded on exit; the SQLite user store persists.

### Frontend (Next.js)

```bash
# Development
cd frontend
npm run dev

# Production
cd frontend
npm ci
npm run build
npm run start
```

- **Stop:** send `SIGTERM` or `SIGINT` (Ctrl+C).

---

## 2. Secret rotation

### LLM provider API key (`LLM_API_KEY`)

1. Generate a new key in your provider.s console; keep the old key active until cutover succeeds.
2. Replace `LLM_API_KEY=<new-key>` in `.env` (or your secret manager). Never paste the value into chat, commits, or logs.
3. Restart the backend process so `provider_from_env()` loads the new credential.
4. Verify with the opt-in live test (synthetic data only; see `docs/runbooks/live-llm.md`):
   ```bash
   cd backend
   RUN_LIVE_LLM=1 python -m pytest tests/live -s
   ```
   Confirm `LIVE_METRICS` reports zero errors and the pinned model ID.
5. Revoke the old key in your provider.s console.
6. **Rollback:** if step 4 fails, restore the previous key in `.env`, restart, and investigate before revoking.

### Audit HMAC pepper (`AUTH_AUDIT_PEPPER`)

1. Generate a new 256-bit random value:
   ```bash
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
2. Update `AUTH_AUDIT_PEPPER` in `.env` (or secret manager) and restart the backend.
3. **Operational impact:** `email_id` in `mbaretrade.audit` (`HMAC-SHA256(AUTH_AUDIT_PEPPER, email)[:16]`) is used for unauthenticated / unknown-email events. Rotating the pepper breaks cross-restart `email_id` correlation across the rotation boundary (`user_id` on authenticated events is unaffected). Record the UTC timestamp of the rotation in the operations log so audit reviewers know which pepper era applies. Leaving `AUTH_AUDIT_PEPPER` unset triggers a startup warning and generates a random per-process pepper, which breaks `email_id` continuity on every restart.

---

## 3. SQLite backup & restore drill

`UserStore` runs SQLite in WAL mode (`PRAGMA journal_mode=WAL`). Never copy a live `.db` file with plain `cp` while the backend is running; always use SQLite's online backup API (`sqlite3.Connection.backup()`), which produces a consistent snapshot safely under WAL.

### Online backup

```bash
python - <<'PY'
import contextlib, os, sqlite3
from datetime import UTC, datetime
from pathlib import Path

src_path = Path(os.environ.get("AUTH_DB_PATH") or "data/mbaretrade.db")
if not src_path.is_file():
    raise SystemExit(f"Source database does not exist: {src_path}")
dst_dir = Path(os.environ.get("BACKUP_DIR") or "backups")
dst_dir.mkdir(parents=True, exist_ok=True)
ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
dst_path = dst_dir / f"mbaretrade-{ts}.db"

with contextlib.closing(sqlite3.connect(src_path, timeout=10)) as src, \
        contextlib.closing(sqlite3.connect(dst_path)) as dst:
    src.backup(dst)
print(f"Backup written to {dst_path}")
PY
```

- Restrict permissions on `data/` and backup files to the service user only (e.g. `chmod 700` on directories, `chmod 600` on backup files on POSIX). Keep backups outside any web-served path.
- **Encryption at rest:** the SQLite database and its backups are not application-layer encrypted. Enforce host full-disk encryption (BitLocker, LUKS, or encrypted cloud volumes) on both the application host and the backup storage target (SEC-CRY-04).

### Restore drill & verification

Run periodically against a staging path and before trusting a backup in an incident:

1. Stop the backend cleanly (`SIGTERM`) so no writer holds the database or WAL files.
2. Move the existing `mbaretrade.db`, `mbaretrade.db-wal`, and `mbaretrade.db-shm` aside to a timestamped rollback folder (do not delete until restore is verified).
3. Copy the chosen backup file to `AUTH_DB_PATH` (default `data/mbaretrade.db`).
4. Verify integrity and table structure without printing PII or password hashes:
   ```bash
   python - <<'PY'
   import os, sqlite3
   db = os.environ.get("AUTH_DB_PATH") or "data/mbaretrade.db"
   with sqlite3.connect(db) as conn:
       check = conn.execute("PRAGMA integrity_check").fetchone()[0]
       assert check == "ok", f"integrity_check failed: {check}"
       for tbl in ("users", "auth_sessions", "login_attempts", "deal_audit"):
           count = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
           print(f"{tbl}: {count} rows")
   PY
   ```
5. Start the backend, confirm `GET /api/health` returns `200`, and verify a known test account can sign in.
6. **Rollback:** if verification fails, stop the backend and restore the files moved aside in step 2.

---

## 4. Reverse-proxy & TLS deployment checklist

Before exposing MbareTrade AI beyond `localhost`:

- [ ] **TLS termination:** terminate TLS 1.2+ at the reverse proxy (nginx, Caddy, or managed load balancer) with valid certificates. Keep the backend bound to `127.0.0.1` (or a private loopback/VPC interface).
- [ ] **HSTS at proxy:** send `Strict-Transport-Security: max-age=31536000; includeSubDomains` from the reverse proxy on all HTTPS responses.
- [ ] **Secure cookies:** confirm `AUTH_COOKIE_SECURE=1` (default). Never set `0` in production.
- [ ] **Explicit CORS origins:** set `CORS_ORIGINS=https://<frontend-host>` (exact scheme + host, no trailing slash, never `*`).
- [ ] **Production flags:** confirm `API_DOCS_ENABLED=0`, `NEXT_PUBLIC_USE_MOCK=0`, and `LLM_MODEL` is pinned (if `LLM_PROVIDER=openai`).
- [ ] **Trusted proxy client IP (review I2 / deviation 5):** start uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy-ip>` (listing only the reverse proxy's actual IP(s), never `*`).:
  - Without `--proxy-headers`, `request.client.host` is the proxy IP for every user, so all clients share one IP throttle bucket (20 sign-in failures / 15 min, 10 sign-ups / hour) and one attacker can lock out every user globally.
  - With `--forwarded-allow-ips=*`, attackers can spoof `X-Forwarded-For` per request and bypass IP throttling.
- [ ] **Single worker:** confirm `--workers 1`.

---

## 5. Incident & breach notification checklist

### Step 1: Containment

1. Identify scope: compromised user account(s), leaked `LLM_API_KEY`, leaked `AUTH_AUDIT_PEPPER`, or host/DB access.
2. Preserve evidence before mutating state: take an online SQLite backup (Section 3) and archive current `mbaretrade.audit` and application logs.
3. If `LLM_API_KEY` may be exposed: rotate immediately (Section 2) and revoke the old key.
4. If credential stuffing or mass account abuse is active: set `AUTH_ALLOW_SIGNUP=0` and restart, and block offending source IPs at the reverse proxy/WAF.

### Step 2: Session revocation

- **Single user:** instruct the user to call `POST /api/auth/signout-all` (Account page → Sign out everywhere), or run the admin CLI to force a password reset and revoke all active sessions for that account:
  ```bash
  cd backend
  python -m app.auth.cli reset-password --email <user-email>
  ```
- **Fleet-wide revocation (suspected host/DB or cookie-jar compromise):**
  1. Stop the backend (`SIGTERM`).
  2. Take a backup snapshot for forensics (Section 3).
  3. Revoke every active session in SQLite (or rotate the DB / force password resets for affected accounts):
     ```bash
     python - <<'PY'
     import os, sqlite3
     db = os.environ.get("AUTH_DB_PATH") or "data/mbaretrade.db"
     with sqlite3.connect(db) as conn:
         cur = conn.execute("UPDATE auth_sessions SET revoked = 1 WHERE revoked = 0")
         conn.commit()
         print(f"Revoked {cur.rowcount} active session(s).")
     PY
     ```
  4. Rotate `AUTH_AUDIT_PEPPER` and `LLM_API_KEY` if host secrets were exposed, then restart the backend.

### Step 3: Audit inspection

1. Inspect `mbaretrade.audit` JSON lines (`ts`, `event`, `request_id`, `user_id` or `email_id`, `ip`) around the incident window.
2. Correlate HTTP errors and suspicious activity using `X-Request-ID` (`request_id`).
3. Confirm redaction invariants held: no plaintext passwords, `scrypt$` hashes, raw `mbt_session` tokens, plaintext emails, API keys, or reservation limits appear in logs.

### Step 4: Breach notification (Zimbabwe CDPA)

> **Not legal advice; confirm with legal counsel before taking notification decisions.**

- Under Zimbabwe's Cyber and Data Protection Act [Chapter 12:07] (CDPA), a data controller must notify the Data Protection Authority (**POTRAZ**) of a personal data breach within **24 hours** of becoming aware of it, and notify affected data subjects where required.
- Assemble the notification record immediately upon confirming a personal-data breach:
  - UTC timestamp of discovery and estimated incident window.
  - Categories and approximate count of affected data subjects and records (e.g. account `email` and `display_name`; note that trading reservation prices are confidential business rules, not personal data).
  - Likely consequences and whether credentials/sessions were exposed.
  - Containment and mitigation actions taken (session revocations, key rotations, patches).
  - Incident lead / Data Protection Officer contact details.
- Escalate to legal counsel and leadership immediately so any required regulatory filing meets the 24-hour clock.
