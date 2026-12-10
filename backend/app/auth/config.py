"""Auth settings (docs/api-contracts.md, "Authentication (v1.1)"; ADR-0007).

Env vars (all optional):
- ``AUTH_DB_PATH``: SQLite user store, default ``<repo>/data/mbaretrade.db``.
- ``AUTH_IDLE_TIMEOUT_S``: idle timeout, default 900 (15 min).
- ``AUTH_ABSOLUTE_TIMEOUT_S``: absolute session lifetime, default 28800 (8 h).
- ``AUTH_COOKIE_SECURE``: ``0`` drops the cookie's ``Secure`` attribute (plain-http dev only).
- ``AUTH_ALLOW_SIGNUP``: ``0`` disables self-service sign-up.
- ``AUTH_AUDIT_PEPPER``: HMAC key for audit email ids (v1.2). Unset: random per process + warning.
- ``DEMO_MODE``: ``true``/``1`` enables ``POST /api/auth/demo`` (one-click, throwaway guest account).
  Off by default; when off the route is not registered at all.
- ``DEMO_GUESTS_PER_HOUR``: guest accounts per client IP per hour in demo mode, default 60.

On Vercel (``VERCEL`` is set) the default database moves to ``/tmp/mbaretrade.db``: the deployment
bundle is read-only and ``/tmp`` is the only writable path. It is recreated on every cold start.

The clock and the password hasher are injectable from code only (tests). There is
deliberately no env knob that weakens the hashing parameters.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from .passwords import PasswordHasher

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = REPO_ROOT / "data" / "mbaretrade.db"
SERVERLESS_DB_PATH = Path("/tmp/mbaretrade.db")  # Vercel: the only writable path

COOKIE_NAME = "mbt_session"
COOKIE_PATH = "/api"
CSRF_HEADER = "X-MBT-CSRF"


def _int(env: Mapping[str, str], key: str, default: int, minimum: int = 1) -> int:
    raw = (env.get(key) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{key} must be an integer") from None
    if value < minimum:
        raise ValueError(f"{key} must be >= {minimum}")
    return value


def _flag(env: Mapping[str, str], key: str, default: bool) -> bool:
    raw = (env.get(key) or "").strip().lower()
    if not raw:
        return default
    return raw not in {"0", "false", "no", "off"}


@dataclass
class AuthSettings:
    db_path: Path = DEFAULT_DB_PATH
    idle_timeout_s: int = 15 * 60
    absolute_timeout_s: int = 8 * 60 * 60
    cookie_secure: bool = True
    allow_signup: bool = True
    # Throttling (contract): 5 failures / account / 15 min -> locked 15 min; 20 failures / IP / 15 min;
    # sign-up 10 / IP / hour.
    account_max_failures: int = 5
    account_window_s: int = 15 * 60
    account_lockout_s: int = 15 * 60
    ip_max_failures: int = 20
    ip_window_s: int = 15 * 60
    signup_max_per_ip: int = 10
    signup_window_s: int = 60 * 60
    audit_pepper: str | None = field(default=None, repr=False)
    # Demo mode (off by default): one-click guest accounts for a public demo. It never relaxes
    # password, cookie, CSRF or ownership rules; guests are ordinary, isolated users.
    demo_mode: bool = False
    demo_guests_per_ip: int = 60
    demo_window_s: int = 60 * 60
    clock: Callable[[], float] = time.time
    hasher: PasswordHasher = field(default_factory=PasswordHasher)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> AuthSettings:
        db = (env.get("AUTH_DB_PATH") or "").strip()
        default_db = SERVERLESS_DB_PATH if (env.get("VERCEL") or "").strip() else DEFAULT_DB_PATH
        return cls(
            db_path=Path(db) if db else default_db,
            idle_timeout_s=_int(env, "AUTH_IDLE_TIMEOUT_S", 15 * 60),
            absolute_timeout_s=_int(env, "AUTH_ABSOLUTE_TIMEOUT_S", 8 * 60 * 60),
            cookie_secure=_flag(env, "AUTH_COOKIE_SECURE", True),
            allow_signup=_flag(env, "AUTH_ALLOW_SIGNUP", True),
            audit_pepper=env.get("AUTH_AUDIT_PEPPER") or None,
            demo_mode=_flag(env, "DEMO_MODE", False),
            demo_guests_per_ip=_int(env, "DEMO_GUESTS_PER_HOUR", 60),
        )
