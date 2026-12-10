# ADR-0007: First-party authentication (sign-in, sign-out, password) to fintech standard

- Date: 2026-12-08. Owner: maintainer. Status: accepted.

**Context.** The user requires fintech-app standards: sign-in and sign-out pages, password handling, and the non-functional requirements a financial app implies even when unstated. Until now any visitor could create and read negotiation sessions, and the frontend silently fell back to an in-browser mock.

**Decision.** See the Authentication section of `docs/api-contracts.md`.
- Server-side sessions behind an opaque HttpOnly `SameSite=Strict` cookie. Not JWTs, so sign-out is real revocation.
- scrypt password hashing (stdlib, no new dependency) and the NIST 800-63B password policy.
- Account lockout and IP throttling.
- CSRF header plus Origin check.
- Idle timeout 15 min, absolute 8 h.
- Each negotiation session is owned by one user; other users get 404.
- JSON audit log; security headers.
- Users live in SQLite (`data/mbaretrade.db`, gitignored, path `AUTH_DB_PATH`). Negotiation sessions stay in memory.

**Alternatives.**
- JWT in localStorage: XSS-exposed and not revocable. Rejected.
- An external IdP (Auth0, Clerk): external service and spend, and it would send user data off-site. Deferred.
- bcrypt or argon2 packages: new dependency for no material gain over scrypt.

**Not yet covered (tracked in `docs/non-functional-requirements.md`).**
- MFA (TOTP).
- Email verification and self-service password reset (need an email provider). An admin CLI reset covers this for now.
- Breached-password API lookups (an external service).
- A persistent negotiation store.

**Consequences.**
- Every API test must authenticate.
- The frontend needs sign-in, sign-up and account pages, a route guard, sign-out, and an idle-timeout warning.
- The automatic offline-mock fallback is removed: the UI must never appear to work while unauthenticated.
