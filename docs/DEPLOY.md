# Deploying MbareTrade AI to Vercel

Two Vercel projects are created from this one repository:

| Project | Root Directory | Framework preset | What it serves |
|---|---|---|---|
| `mbaretrade-api` | `backend` | FastAPI (auto-detected) | `/api/*` from `app/api/main.py` |
| `mbaretrade-ai` | `frontend` | Next.js | The UI; proxies `/api/*` to the API project |

Nothing here needs a secret. With the defaults below the backend runs the deterministic mock LLM, and
a visitor clicks **Try the demo (no sign-up)** to get a throwaway guest account.

> Status: the configuration was verified locally. Lint, typecheck, `next build` and the full test suites pass;
> the backend ran from a copy of `backend/` alone with `VERCEL=1` and the frontend ran through the
> `BACKEND_URL` proxy. It has **not** been deployed to Vercel yet. The first real deploy is the final check.

## Why the frontend proxies the API

The session cookie is `HttpOnly; Secure; SameSite=Strict; Path=/api` (ADR-0007). `vercel.app` is on the
Public Suffix List, so `mbaretrade-ai.vercel.app` and `mbaretrade-api.vercel.app` are **different sites**.
The browser would never send a `SameSite=Strict` cookie from one to the other. Loosening the cookie
would weaken security outside demo mode, so the frontend sets up a Next.js rewrite instead
(`frontend/next.config.ts`):

```
browser ──/api/*──▶ mbaretrade-ai (Next.js rewrite) ──▶ BACKEND_URL/api/*  (FastAPI)
```

The browser only ever talks to one origin, so the cookie is first-party. Next.js forwards the browser's
`Origin` header, which the backend's CSRF check matches against `CORS_ORIGINS`.

## 1. Backend project (`backend/`)

How Vercel finds the app:

- `backend/pyproject.toml` has `[tool.vercel] entrypoint = "app.api.main:app"`, and dependencies are installed from `[project].dependencies`.
- `backend/.python-version` pins Python 3.12.
- `backend/vercel.json` sets `maxDuration: 60` and keeps `tests/` out of the bundle.
- The demo briefs are bundled at `backend/app/data/practice_briefs.json`, because files outside the
  root directory are not in the bundle. A test fails if this copy drifts from the root copy.
- When `VERCEL` is set (Vercel sets it automatically), SQLite defaults to `/tmp/mbaretrade.db`, the only
  writable path. The schema is created on every cold start (`DEMO_MODE=true` creates it eagerly).

Steps (dashboard):

1. **Add New → Project →** import `LibertyMrape/mbaretrade-ai`.
2. Set **Root Directory** to `backend`. The preset should show **FastAPI**. Leave the build and output settings at their defaults.
3. Add environment variables (Production, and Preview if you want previews to work):

| Variable | Value | Notes |
|---|---|---|
| `DEMO_MODE` | `true` | Enables `POST /api/auth/demo` (guest accounts). |
| `CORS_ORIGINS` | `https://mbaretrade-ai.vercel.app` | The frontend's exact origin. Use commas for more than one. Never use `*`. |
| `AUTH_AUDIT_PEPPER` | 32+ random bytes, e.g. output of `openssl rand -hex 32` | Mark it **Sensitive**. If unset, the backend uses a random value per instance and logs a warning. |
| `DEMO_GUESTS_PER_HOUR` | `60` (optional) | Guest accounts per client IP per hour. See the limitations below. |
| `LLM_PROVIDER` | leave unset (= `mock`) | Optional live mode: `openai` + `LLM_API_KEY` (Sensitive) + a pinned `LLM_MODEL`. |
| `API_DOCS_ENABLED` | leave unset (`0`) | `1` exposes `/api/docs`. |

4. **Deploy**, then check: `curl https://mbaretrade-api.vercel.app/api/health` should return
   `{"ok":true,"mode":"mock","demo":true}`.

CLI equivalent (from the repo root):

```bash
cd backend
vercel link                      # create/link the mbaretrade-api project (Root Directory = backend)
vercel env add DEMO_MODE production
vercel env add CORS_ORIGINS production
vercel env add AUTH_AUDIT_PEPPER production   # then mark it Sensitive in the dashboard
vercel deploy --prod
```

## 2. Frontend project (`frontend/`)

1. **Add New → Project →** import the same repository again.
2. Set **Root Directory** to `frontend`. The preset should show **Next.js**.
3. Environment variables (all are read at **build** time, so redeploy after changing them):

| Variable | Value | Notes |
|---|---|---|
| `BACKEND_URL` | `https://mbaretrade-api.vercel.app` | Server-only proxy target, no trailing slash. |
| `NEXT_PUBLIC_API_BASE` | `/` | Makes the browser call its own origin (the proxy). |
| `NEXT_PUBLIC_DEMO_LOGIN` | `1` | Shows **Try the demo (no sign-up)** on `/signin`. |

4. **Deploy.** If the frontend URL differs from what you put in the backend's `CORS_ORIGINS`, update
   `CORS_ORIGINS` and redeploy the backend. Otherwise every POST fails with `403 csrf_failed`.
5. Smoke test: open `https://mbaretrade-ai.vercel.app/signin`, click **Try the demo**, skip the intro,
   pick a stall, then **Start haggling**. Locally this took under 2 s from click to trading floor.

## Limitations of the serverless setup (read before sharing the link)

- **State is per instance and temporary.** Negotiations live in process memory (`SessionStore`), and
  users and auth sessions live in `/tmp` SQLite. Fluid compute reuses a warm instance, so a
  low-traffic demo works. A cold start, or traffic spread over two instances, makes a visitor look
  signed out ("session expired"); clicking **Try the demo** again recovers. Deal receipts written to
  `deal_audit` disappear with the instance. **This is a demo deployment, not a production one.**
  For production, run the backend as one long-lived process (`uvicorn app.api.main:app --workers 1`
  on Render, Fly.io, Railway or a VM, with `AUTH_DB_PATH` on a persistent volume), or move sessions
  and users to an external store such as Postgres or Redis. That move is not built.
- **Per-IP throttles are effectively global behind the proxy.** The backend deliberately ignores
  `X-Forwarded-For` (`app/auth/routes.py::client_ip`), so every request seems to come from the
  frontend's egress address. Sign-in lockout (20 failures per IP per 15 min), sign-up (10 per hour) and
  guest creation (`DEMO_GUESTS_PER_HOUR`) are therefore shared by all visitors. Raise
  `DEMO_GUESTS_PER_HOUR` if the demo gets traffic. Do not add proxy-header trust without pinning it to
  Vercel's proxy.
- **Cold start cost.** The function imports numpy, pandas and scikit-learn. The first `/api/market/*` or
  `/api/sms/*` call fits the synthetic market model (about 8 s on a laptop). The first `/api/ml/*` call
  trains the advisory models. `maxDuration` is 60 s.
- **Bundle size.** Runtime packages total about 290 MB on disk (numpy 34 MB, pandas 76 MB, scipy 116 MB,
  scikit-learn 47 MB, measured from Windows wheels). That is under Vercel's 500 MB Python limit but not
  verified on Vercel.
- **Preview deployments** get new URLs. Add them to the backend's `CORS_ORIGINS`, or demo sign-in on a
  preview fails with `csrf_failed`.

## Fallback: frontend-only demo (no backend)

Set `NEXT_PUBLIC_USE_MOCK=1` on the frontend project and leave out `BACKEND_URL`. An in-browser mock
then answers the negotiation and auth calls, with a visible "Demo mode – not secure" badge. Market,
logistics and SMS pages need the real backend and say so. This is the most robust public demo, but it
does not exercise the Python engine.

## Local equivalent of the Vercel setup

```bash
# terminal 1: backend (repo root/.env is optional)
cd backend && DEMO_MODE=true CORS_ORIGINS=http://localhost:3000 python -m uvicorn app.api.main:app --port 8000
# terminal 2: frontend through the proxy
cd frontend && BACKEND_URL=http://127.0.0.1:8000 NEXT_PUBLIC_API_BASE=/ NEXT_PUBLIC_DEMO_LOGIN=1 npm run build && npx next start -p 3000
```
