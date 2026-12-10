# MbareTrade AI frontend

A trading console for negotiating against the MbareTrade AI agent. You play the **opponent**; the agent is the buyer or seller you pick at setup.

Built with Next.js 16 (App Router), TypeScript (strict), Tailwind CSS v4, hand-written shadcn-style components (`components/ui/`) and lucide-react icons. The API contract is `../docs/api-contracts.md`.

## Run

```bash
cd frontend
npm install
npm run dev          # http://localhost:3000
```

Other scripts:

```bash
npm run build        # production build
npm start            # serve the production build
npm run lint         # ESLint
npx tsc --noEmit     # type check
```

The backend's CORS allows `http://localhost:3000`, so keep the dev server on port 3000 when using the real backend.

## Environment

Copy `.env.example` to `.env.local`. `NEXT_PUBLIC_*` values are inlined into the browser bundle at build time, so never put secrets in them.

| Variable | Default | Purpose |
|---|---|---|
| `NEXT_PUBLIC_API_BASE` | `http://localhost:8000` | Backend base URL |
| `NEXT_PUBLIC_USE_MOCK` | unset | `1` uses the in-browser mock API and mock auth (demo only, not secure) |
| `NEXT_PUBLIC_MOCK_IDLE_TIMEOUT_S` | `900` | Mock mode only: idle timeout (60–3600 s), e.g. `150` to see the idle warning quickly |

## Mock mode

`lib/mock-api.ts` implements the negotiation endpoints and the v1.1/v1.2 auth endpoints in the browser, using the contract types only. It is used **only** when `NEXT_PUBLIC_USE_MOCK=1`, and every screen then shows a **Demo mode – not secure** badge. Mock accounts live in the tab's `sessionStorage`.

There is **no automatic offline fallback** (ADR-0007). If the backend cannot be reached, the app shows **Service unavailable** and never appears to work while signed out.

## Authentication

- `/signin`, `/signup` (public), `/account` and `/` (signed in), `/privacy`, `/terms` (public).
- The session cookie is HttpOnly on the API origin, so the route guard is client-side: `components/auth/auth-gate.tsx` calls `GET /api/auth/me` and renders only a skeleton until it succeeds. Any 401 except `invalid_credentials` goes to `/signin?next=...`.
- Every request uses `credentials: "include"`; every non-GET sends `X-MBT-CSRF: 1`.
- `?next=` is validated by `lib/auth/redirect.ts` (same-origin relative paths only).
- Idle warning 2 minutes before the server's idle expiry (`components/auth/idle-warning.tsx`).
- Security headers and the CSP are set in `next.config.ts` (see the comment there for why `'unsafe-inline'` is used instead of nonces).
- Cache Components keeps hidden routes in the DOM: use `useId` for form ids, and scope end-to-end locators to visible elements.

The mock agent works only from public scenario data (market low and high). It has no reservation price, quantity cap or brief story. It opens at the edge of the market band, concedes toward the midpoint, accepts offers at or better than its next counter, and accepts when you say "deal" or "ok" to its standing offer. Saying "no deal" or "walk away" ends the session. Mock sessions live in memory and vanish on reload. **Mock results are not evidence of real agent behaviour.**

## Structure

```
app/                     layout, page, global styles
components/app-shell.tsx boot, resume, screen switching
components/session-setup.tsx
components/workspace/    header, timeline, offer panels, composer, outcome banner
components/ui/           button, badge, panel, alert
lib/types.ts             contract types (mirror docs/api-contracts.md)
lib/api.ts               typed client, response sanitising, transport selection
lib/mock-api.ts          in-browser mock
lib/money.ts             integer-cent money helpers
lib/session-store.ts     localStorage (session_id only)
```

## Rules the UI follows

- **Money is never a float.** Values are shown exactly as the API sends them. The offer gap is computed in integer cents parsed from the 2-dp strings. USD and ZiG are never compared or converted.
- **Deals:** the agreement banner appears only when `status === "agreed"` and `agreement !== null`. Nothing is inferred from message text.
- **Confidential data:** the UI never stores, shows or derives the agent's reservation price, `max_qty`, `story` or brief `kind`. `lib/api.ts` copies only contract fields out of every response, so unexpected server fields never reach UI state. Only `session_id` is kept in `localStorage`.
- **Sending:** each send gets a `crypto.randomUUID()` `message_id`. Retrying after a 503 or network failure reuses it, so the server never counts a message twice. A 409 `session_closed` refreshes the session and locks the composer. A 404 returns you to setup.
- **Untrusted text:** agent and opponent text is rendered as plain text (React escaping), never as HTML.
