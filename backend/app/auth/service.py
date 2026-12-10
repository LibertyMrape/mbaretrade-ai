"""Auth use cases: sign-up, sign-in, sessions (issue/validate/slide/revoke/rotate), password change.

Session tokens are 256-bit random values (``secrets.token_urlsafe(32)``). Only their SHA-256 is
stored. A session is valid while ``now < last_seen + idle`` and ``now < created_at + absolute``;
at the exact boundary it has expired.
"""

from __future__ import annotations

import hashlib
import secrets
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from . import store as st
from .audit import Auditor, resolve_pepper
from .config import AuthSettings
from .policy import PolicyError, check_password, normalise_email, validate_display_name
from .store import EmailTaken, UserRow, UserStore
from .throttle import Throttle

MAX_TOKEN_CHARS = 128
# Raw password inputs above this are rejected before any hashing work (bounds CPU per request).
MAX_PASSWORD_INPUT = 1024


class AuthError(Exception):
    """``detail`` is fixed, safe-to-display text; it never echoes user input."""

    def __init__(self, status: int, code: str, detail: str, retry_after: int | None = None) -> None:
        super().__init__(code)
        self.status, self.code, self.detail, self.retry_after = status, code, detail, retry_after


def _invalid_credentials() -> AuthError:
    return AuthError(401, "invalid_credentials", "Email or password is incorrect.")


def _unauthenticated() -> AuthError:
    return AuthError(401, "unauthenticated", "Sign in required.")


def _expired() -> AuthError:
    return AuthError(401, "session_expired", "Your session has expired. Please sign in again.")


def _too_many(retry_after: int) -> AuthError:
    return AuthError(429, "too_many_attempts", "Too many attempts. Try again later.", retry_after)


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class AuthContext:
    user: UserRow
    token_sha256: str
    created_at: float
    last_seen: float

    def public_user(self) -> dict:
        return public_user(self.user)


def public_user(u: UserRow) -> dict:
    return {"id": u.id, "email": u.email, "display_name": u.display_name, "created_at": iso(u.created_at)}


class AuthService:
    def __init__(self, settings: AuthSettings, store: UserStore | None = None) -> None:
        self.s = settings
        self.store = store or UserStore(settings.db_path)
        self.throttle = Throttle(self.store, settings)
        audit_clock = time.monotonic if settings.clock is time.time else settings.clock
        self.audit = Auditor(resolve_pepper(settings.audit_pepper), clock=audit_clock)

    @property
    def now(self) -> float:
        return self.s.clock()

    def expires_at(self, ctx: AuthContext) -> float:
        return ctx.created_at + self.s.absolute_timeout_s

    def idle_expires_at(self, ctx: AuthContext) -> float:
        return ctx.last_seen + self.s.idle_timeout_s

    # ---- sessions --------------------------------------------------------------------------

    def issue(self, user_id: str) -> str:
        token = secrets.token_urlsafe(32)
        now = self.now
        self.store.insert_session(token_digest(token), user_id, now)
        self.store.prune_sessions(now - 2 * self.s.absolute_timeout_s)
        return token

    def authenticate(self, token: str | None, ip: str | None) -> AuthContext:
        """Validate and slide. Raises ``unauthenticated`` or ``session_expired``."""
        if not token or len(token) > MAX_TOKEN_CHARS or not token.isascii():
            raise _unauthenticated()
        digest = token_digest(token)
        row = self.store.get_session(digest)
        if row is None or row.revoked == st.REVOKED:
            raise _unauthenticated()
        if row.revoked == st.EXPIRED:
            raise _expired()
        now = self.now
        if now >= row.last_seen + self.s.idle_timeout_s or now >= row.created_at + self.s.absolute_timeout_s:
            if self.store.mark_session(digest, st.EXPIRED):
                self.audit("session_expired", ts=now, ip=ip, user_id=row.user_id)
            raise _expired()
        user = self.store.user_by_id(row.user_id)
        if user is None:
            raise _unauthenticated()
        self.store.touch_session(digest, now)
        return AuthContext(user, digest, row.created_at, now)

    def revoke(self, token: str | None) -> str | None:
        """Revoke one session (idempotent). Returns its user id when known."""
        if not token or len(token) > MAX_TOKEN_CHARS or not token.isascii():
            return None
        digest = token_digest(token)
        row = self.store.get_session(digest)
        if row is None:
            return None
        self.store.mark_session(digest, st.REVOKED)
        return row.user_id

    def rotate(self, old_token: str | None, user_id: str) -> str:
        """Revoke whatever session the client presented and issue a fresh token."""
        self.revoke(old_token)
        return self.issue(user_id)

    def revoke_all(self, user_id: str, except_sha256: str | None = None) -> int:
        return self.store.revoke_user_sessions(user_id, except_sha256)

    # ---- use cases -------------------------------------------------------------------------

    def signup(self, email: str, display_name: str, password: str, ip: str,
               old_token: str | None = None) -> tuple[UserRow, str]:
        if not self.s.allow_signup:
            raise AuthError(403, "signup_disabled", "Sign-up is disabled.")
        wait = self.throttle.signup_blocked(ip)
        if wait is not None:
            self.audit("signup_throttled", ts=self.now, ip=ip)
            raise _too_many(wait)
        self.throttle.record_signup(ip)
        user = self.create_user(email, display_name, password)
        self.audit("signup", ts=self.now, ip=ip, user_id=user.id)
        return user, self.rotate(old_token, user.id)

    def create_user(self, email: str, display_name: str, password: str) -> UserRow:
        """Validate and insert. Raises AuthError (422/409)."""
        try:
            email_n = normalise_email(email)
            name = validate_display_name(display_name)
            if len(password) > MAX_PASSWORD_INPUT:
                raise PolicyError("password", "Password must be at most 128 characters.")
            pw = check_password(password, email_n)
        except PolicyError as e:
            if e.field == "password":
                raise AuthError(422, "weak_password", e.reason) from None
            raise AuthError(422, "invalid_request", f"invalid fields: {e.field}") from None
        if self.store.user_by_email(email_n) is not None:
            raise AuthError(409, "email_taken", "An account with this email already exists.")
        now = self.now
        user = UserRow(str(uuid.uuid4()), email_n, name, self.s.hasher.hash(pw), now, now)
        try:
            self.store.create_user(user)
        except EmailTaken:
            raise AuthError(409, "email_taken", "An account with this email already exists.") from None
        return user

    def signin(self, email: str, password: str, ip: str, old_token: str | None = None) -> tuple[UserRow, str]:
        # Shape problems are reported exactly like a wrong password (no enumeration, no 422 oracle).
        try:
            email_n = normalise_email(email)
        except PolicyError:
            email_n = email.strip().lower()[:254]
        wait, ticket = self.throttle.begin_signin(email_n, ip)  # atomic check + provisional failure
        if wait is not None or ticket is None:
            self.audit("signin_locked", ts=self.now, ip=ip, email=email_n)
            raise _too_many(wait or 1)
        user = self.store.user_by_email(email_n)
        ok = False
        if len(password) > MAX_PASSWORD_INPUT:
            self.s.hasher.dummy_verify("x")
        elif user is None:
            self.s.hasher.dummy_verify(password)
        else:
            ok = self.s.hasher.verify(password, user.password_hash)
        self.throttle.finish_signin(ticket, ok and user is not None)
        if not ok or user is None:
            self.audit("signin_fail", ts=self.now, ip=ip, user_id=user.id if user else None, email=email_n)
            raise _invalid_credentials()
        if self.s.hasher.needs_rehash(user.password_hash):
            self.store.set_password(user.id, self.s.hasher.hash(password), self.now)
        self.audit("signin_ok", ts=self.now, ip=ip, user_id=user.id)
        return user, self.rotate(old_token, user.id)

    def demo_signin(self, ip: str, old_token: str | None = None) -> tuple[UserRow, str]:
        """Demo mode only: create a throwaway guest account and sign it in.

        Every call makes a fresh, isolated user (guests never share negotiations). The random
        password is hashed like any other and never returned, so a guest account cannot be signed
        into again; it simply expires with its session. Nothing here relaxes the normal rules.
        """
        if not self.s.demo_mode:
            raise AuthError(404, "not_found", "Request not supported.")
        wait = self.throttle.demo_blocked(ip)
        if wait is not None:
            self.audit("demo_throttled", ts=self.now, ip=ip)
            raise _too_many(wait)
        self.throttle.record_demo(ip)
        email = f"guest-{secrets.token_hex(6)}@demo.mbaretrade.app"
        user = self.create_user(email, "Guest trader", secrets.token_urlsafe(32))
        self.audit("demo_signin", ts=self.now, ip=ip, user_id=user.id)
        return user, self.rotate(old_token, user.id)

    def signout(self, token: str | None, ip: str) -> None:
        user_id = self.revoke(token)
        self.audit("signout", ts=self.now, ip=ip, user_id=user_id)

    def signout_all(self, ctx: AuthContext, ip: str) -> None:
        self.revoke_all(ctx.user.id)
        self.audit("signout_all", ts=self.now, ip=ip, user_id=ctx.user.id)

    def change_password(self, ctx: AuthContext, current: str, new: str, ip: str) -> str:
        """Verify, re-hash, revoke every session of the user, return a fresh token."""
        email = ctx.user.email
        self._verify_current(ctx, current, ip)
        try:
            if len(new) > MAX_PASSWORD_INPUT:
                raise PolicyError("password", "Password must be at most 128 characters.")
            pw = check_password(new, email)
        except PolicyError as e:
            raise AuthError(422, "weak_password", e.reason) from None
        self.store.set_password(ctx.user.id, self.s.hasher.hash(pw), self.now)
        self.revoke_all(ctx.user.id)
        token = self.issue(ctx.user.id)
        self.audit("password_changed", ts=self.now, ip=ip, user_id=ctx.user.id)
        return token

    def _verify_current(self, ctx: AuthContext, password: str, ip: str) -> None:
        """Re-authentication for sensitive actions; failures count toward the account lockout."""
        wait, ticket = self.throttle.begin_signin(ctx.user.email, ip)  # atomic (review M8 H1)
        if wait is not None or ticket is None:
            self.audit("signin_locked", ts=self.now, ip=ip, user_id=ctx.user.id)
            raise _too_many(wait or 1)
        if not (len(password) <= MAX_PASSWORD_INPUT and self.s.hasher.verify(password, ctx.user.password_hash)):
            self.audit("signin_fail", ts=self.now, ip=ip, user_id=ctx.user.id)
            raise _invalid_credentials()
        self.throttle.finish_signin(ticket, True)

    def delete_account(self, ctx: AuthContext, password: str, ip: str) -> None:
        """Verify the password, then delete the user and all of their auth sessions (v1.2)."""
        self._verify_current(ctx, password, ip)
        self.revoke_all(ctx.user.id)
        self.store.delete_user(ctx.user.id)
        self.throttle.reset_account(ctx.user.email)
        self.audit("account_deleted", ts=self.now, ip=ip, user_id=ctx.user.id)

    def reset_password(self, email: str, new: str) -> UserRow:
        """Admin (CLI) reset: sets the password, revokes all sessions, clears the lockout."""
        email_n = normalise_email(email)
        user = self.store.user_by_email(email_n)
        if user is None:
            raise AuthError(404, "user_not_found", "No such user.")
        try:
            pw = check_password(new, email_n)
        except PolicyError as e:
            raise AuthError(422, "weak_password", e.reason) from None
        self.store.set_password(user.id, self.s.hasher.hash(pw), self.now)
        self.revoke_all(user.id)
        self.throttle.reset_account(email_n)
        return user
