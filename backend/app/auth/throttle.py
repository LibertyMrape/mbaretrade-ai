"""Sign-in throttling and account lockout (contract v1.1).

- Account: ``account_max_failures`` failures inside ``account_window_s`` lock the account for
  ``account_lockout_s`` from the failure that crossed the threshold, even for the right password.
  A successful sign-in starts a fresh count. Keyed by a hash of the normalised email, so unknown
  emails lock exactly like real ones (no enumeration through lockout behaviour).
- Client IP: ``ip_max_failures`` failures inside ``ip_window_s`` block that IP for ``ip_window_s``.
  Successes never reset the IP count.
- Sign-up: ``signup_max_per_ip`` attempts per ``signup_window_s`` per IP.
Attempts made while locked are not recorded, so a lock cannot be extended indefinitely by retrying.

Concurrency (security review M8, finding H1): the check and the recording of an attempt are one
atomic step (``begin_signin``). The attempt is recorded as a failure *before* the password is
verified and turned into a success afterwards (``finish_signin``). Otherwise N concurrent guesses
all pass the check before any failure is stored, and the 5-failure lockout allows about one guess
per worker thread instead of 5. The lock is per process (the API runs as one process).
"""

from __future__ import annotations

import hashlib
import math
import threading
from collections import deque

from .config import AuthSettings
from .store import UserStore

ACCOUNT, IP, SIGNUP, DEMO = "acct", "ip", "signup", "demo"


def account_key(email: str) -> str:
    return hashlib.sha256(email.encode("utf-8")).hexdigest()


def _locked_until(failures: list[float], threshold: int, window: float, lockout: float) -> float | None:
    """Latest unlock time implied by any run of ``threshold`` failures within ``window``."""
    run: deque[float] = deque()
    until = None
    for at in failures:
        run.append(at)
        while run and run[0] <= at - window:
            run.popleft()
        if len(run) >= threshold:
            until = at + lockout
    return until


class Throttle:
    def __init__(self, store: UserStore, settings: AuthSettings) -> None:
        self.store, self.s = store, settings
        self._lock = threading.Lock()

    @property
    def _prune_before(self) -> float:
        horizon = max(self.s.account_window_s + self.s.account_lockout_s, 2 * self.s.ip_window_s,
                      self.s.signup_window_s, self.s.demo_window_s)
        return self.s.clock() - 2 * horizon

    def _retry(self, until: float | None, now: float) -> int | None:
        if until is None or now >= until:
            return None
        return max(1, math.ceil(until - now))

    def signin_blocked(self, email: str, ip: str) -> int | None:
        """Seconds until sign-in may be retried, or None if allowed."""
        now = self.s.clock()
        acct = self.store.attempts(ACCOUNT, account_key(email), now - self.s.account_window_s
                                   - self.s.account_lockout_s)
        # Rows are in insertion order: only failures after the latest success count.
        last_ok = max((i for i, (_, ok) in enumerate(acct) if ok), default=-1)
        acct_fail = [at for at, ok in acct[last_ok + 1:] if not ok]
        a = self._retry(_locked_until(acct_fail, self.s.account_max_failures, self.s.account_window_s,
                                      self.s.account_lockout_s), now)
        ip_fail = [at for at, ok in self.store.attempts(IP, ip, now - 2 * self.s.ip_window_s) if not ok]
        b = self._retry(_locked_until(ip_fail, self.s.ip_max_failures, self.s.ip_window_s, self.s.ip_window_s), now)
        waits = [w for w in (a, b) if w is not None]
        return max(waits) if waits else None

    def record_signin(self, email: str, ip: str, success: bool) -> tuple[int, int]:
        now = self.s.clock()
        return (self.store.record_attempt(ACCOUNT, account_key(email), now, success, self._prune_before),
                self.store.record_attempt(IP, ip, now, success, self._prune_before))

    def begin_signin(self, email: str, ip: str) -> tuple[int | None, tuple[int, int] | None]:
        """Atomically: return ``(wait, None)`` if blocked, else record a provisional failure and
        return ``(None, ticket)``. Pass the ticket to ``finish_signin`` once the password is checked."""
        with self._lock:
            wait = self.signin_blocked(email, ip)
            if wait is not None:
                return wait, None
            return None, self.record_signin(email, ip, False)

    def finish_signin(self, ticket: tuple[int, int], success: bool) -> None:
        if success:
            self.store.mark_attempts_succeeded(ticket)

    def reset_account(self, email: str) -> None:
        self.store.clear_attempts(ACCOUNT, account_key(email))

    def signup_blocked(self, ip: str) -> int | None:
        now = self.s.clock()
        recent = self.store.attempts(SIGNUP, ip, now - self.s.signup_window_s)
        recent = [at for at, _ in recent if at > now - self.s.signup_window_s]
        if len(recent) < self.s.signup_max_per_ip:
            return None
        oldest_relevant = recent[-self.s.signup_max_per_ip]
        return self._retry(oldest_relevant + self.s.signup_window_s, now) or 1

    def record_signup(self, ip: str) -> None:
        self.store.record_attempt(SIGNUP, ip, self.s.clock(), True, self._prune_before)

    def demo_blocked(self, ip: str) -> int | None:
        """Demo mode only: cap throwaway guest accounts per IP (``demo_guests_per_ip`` per hour)."""
        now = self.s.clock()
        recent = [at for at, _ in self.store.attempts(DEMO, ip, now - self.s.demo_window_s)
                  if at > now - self.s.demo_window_s]
        if len(recent) < self.s.demo_guests_per_ip:
            return None
        return self._retry(recent[-self.s.demo_guests_per_ip] + self.s.demo_window_s, now) or 1

    def record_demo(self, ip: str) -> None:
        self.store.record_attempt(DEMO, ip, self.s.clock(), True, self._prune_before)
