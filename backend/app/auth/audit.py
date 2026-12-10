"""Security audit log: logger ``mbaretrade.audit``, one JSON object per line.

Fields: ts (ISO-8601 UTC), event, request_id, user_id or email_id, ip, plus optional allow-listed
public detail fields (e.g. deal terms or access-control failure reason/route). ``email_id``
(unknown users) is ``HMAC-SHA256(AUTH_AUDIT_PEPPER, email)[:16]`` (contract v1.2), so log readers
cannot confirm a guessed email offline without the pepper.
Never logged: passwords, tokens, cookie values, full emails, reservation prices, opponent text.
"""

from __future__ import annotations

import contextvars
import hashlib
import hmac
import json
import logging
import secrets
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime

audit_log = logging.getLogger("mbaretrade.audit")
_warn = logging.getLogger("mbaretrade.auth")

# Set per request by RequestContextMiddleware; read by every audit line.
request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("mbt_request_id", default=None)

EVENTS = frozenset({
    "signup", "signin_ok", "signin_fail", "signin_locked", "signout", "signout_all",
    "password_changed", "session_expired", "password_reset_cli", "user_created_cli",
    "signup_throttled", "account_deleted", "data_exported", "demo_signin", "demo_throttled",
    "deal_agreed", "deal_ended",
    "csrf_failed", "access_denied", "rate_limited",
})

# Strict allow-list of safe public detail keys: blocks accidental logging of secrets or opponent text.
DETAIL_KEYS = frozenset({
    "session_id", "scenario_id", "agent_role", "status", "turn",
    "unit_price", "quantity", "currency", "total_price", "reason", "route",
})

NOISY_EVENTS = frozenset({"csrf_failed", "access_denied", "rate_limited"})
DEFAULT_NOISY_LIMIT = 10
DEFAULT_NOISY_WINDOW_S = 60.0
_MAX_NOISY_BUCKETS = 4096


def resolve_pepper(raw: str | None) -> bytes:
    """Pepper from env, or a random per-process one (with a warning: ids then differ across restarts)."""
    if raw and raw.strip():
        return raw.strip().encode("utf-8")
    _warn.warning("AUTH_AUDIT_PEPPER is not set; using a random per-process pepper for audit email ids")
    return secrets.token_bytes(32)


def email_id(email: str, pepper: bytes) -> str:
    return hmac.new(pepper, email.strip().lower().encode("utf-8"), hashlib.sha256).hexdigest()[:16]


def ensure_handler() -> None:
    """Make audit lines visible by default (stderr) without duplicating them if the host app
    configured logging. Propagation stays on so pytest's caplog and root handlers see them."""
    if not audit_log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        audit_log.addHandler(handler)
    if audit_log.level == logging.NOTSET:
        audit_log.setLevel(logging.INFO)


class Auditor:
    def __init__(
        self,
        pepper: bytes,
        *,
        clock: Callable[[], float] = time.monotonic,
        noisy_limit: int = DEFAULT_NOISY_LIMIT,
        noisy_window_s: float = DEFAULT_NOISY_WINDOW_S,
    ) -> None:
        self._pepper = pepper
        self._clock = clock
        self._noisy_limit = noisy_limit
        self._noisy_window_s = float(noisy_window_s)
        self._lock = threading.Lock()
        self._noisy_buckets: dict[tuple[str, str], deque[float]] = {}

    def _allow_noisy(self, event: str, key: str) -> bool:
        bucket_key = (event, key)
        with self._lock:
            now = self._clock()
            cutoff = now - self._noisy_window_s
            bucket = self._noisy_buckets.get(bucket_key)
            if bucket is None:
                if len(self._noisy_buckets) >= _MAX_NOISY_BUCKETS:
                    self._prune_noisy(cutoff)
                bucket = deque()
                self._noisy_buckets[bucket_key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self._noisy_limit:
                return False
            bucket.append(now)
            return True

    def _prune_noisy(self, cutoff: float) -> None:
        stale = [k for k, q in self._noisy_buckets.items() if not q or q[-1] <= cutoff]
        for k in stale:
            del self._noisy_buckets[k]
        if len(self._noisy_buckets) >= _MAX_NOISY_BUCKETS:
            oldest = sorted(self._noisy_buckets.items(), key=lambda item: item[1][-1])
            for k, _ in oldest[: max(1, len(oldest) // 2)]:
                del self._noisy_buckets[k]

    def __call__(
        self,
        event: str,
        *,
        ts: float,
        ip: str | None,
        user_id: str | None = None,
        email: str | None = None,
        details: dict[str, str | int | None] | None = None,
    ) -> bool:
        if event not in EVENTS:
            raise ValueError("unknown audit event")
        validated_details: dict[str, str | int | None] = {}
        if details:
            for k, v in details.items():
                if k not in DETAIL_KEYS:
                    raise ValueError(f"disallowed audit detail key: {k!r}")
                if isinstance(v, bool) or (v is not None and not isinstance(v, (str, int))):
                    raise TypeError(f"audit detail {k!r} must be str, int, or None")
                validated_details[k] = v
        if event in NOISY_EVENTS:
            key = user_id if user_id is not None else (ip or "unknown")
            if not self._allow_noisy(event, key):
                return False
        record: dict[str, str | int | None] = {
            "ts": datetime.fromtimestamp(ts, UTC).isoformat().replace("+00:00", "Z"),
            "event": event,
            "request_id": request_id_var.get(),
        }
        if user_id is not None:
            record["user_id"] = user_id
        elif email is not None:
            record["email_id"] = email_id(email, self._pepper)
        record["ip"] = ip
        if validated_details:
            record.update(validated_details)
        audit_log.info(json.dumps(record, separators=(",", ":"), ensure_ascii=True))
        return True
