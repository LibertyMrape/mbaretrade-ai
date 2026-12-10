"""scrypt password hashing (stdlib only).

Format: ``scrypt$N$r$p$<salt b64>$<hash b64>`` (URL-safe base64, no padding). Parameters are
read back from the stored string, so they can be raised later without breaking old hashes
(``needs_rehash`` reports when a stored hash is weaker than the current policy).
The comparison is constant-time (``hmac.compare_digest``).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import unicodedata

SCHEME = "scrypt"
DEFAULT_N = 2**15
DEFAULT_R = 8
DEFAULT_P = 3
SALT_BYTES = 16
KEY_BYTES = 32
# Upper bound on any parameters we will *verify* (a tampered row must not exhaust memory/CPU).
_MAX_N = 2**20
_MAX_R = 16
_MAX_P = 16
# ...and on their combination (review M8, L3): a hostile row such as N=2^17, r=8, p=16 passed the
# per-field caps yet cost ~16 s of CPU per sign-in. Allow 8x today's work and at most 256 MiB.
_MAX_WORK = 8 * DEFAULT_N * DEFAULT_R * DEFAULT_P
_MAX_MEM = 256 * 1024 * 1024


def _params_ok(n: int, r: int, p: int) -> bool:
    return (2 <= n <= _MAX_N and not n & (n - 1) and 1 <= r <= _MAX_R and 1 <= p <= _MAX_P
            and n * r * p <= _MAX_WORK and 128 * r * n <= _MAX_MEM)


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def normalise(password: str) -> str:
    """NFKC, as NIST SP 800-63B recommends. Never truncated."""
    return unicodedata.normalize("NFKC", password)


def _maxmem(n: int, r: int, p: int) -> int:
    # OpenSSL needs about 128*r*(N + p + 2) bytes; allow double headroom.
    return 2 * 128 * r * (n + p + 2) + 1024 * 1024


class PasswordHasher:
    """Production parameters are the defaults. Tests may construct a cheaper hasher in code;
    nothing reads these from the environment."""

    def __init__(self, n: int = DEFAULT_N, r: int = DEFAULT_R, p: int = DEFAULT_P) -> None:
        if not _params_ok(n, r, p):
            raise ValueError("invalid scrypt parameters")
        self.n, self.r, self.p = n, r, p
        self._dummy: str | None = None

    @staticmethod
    def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
        return hashlib.scrypt(normalise(password).encode("utf-8"), salt=salt, n=n, r=r, p=p,
                              maxmem=_maxmem(n, r, p), dklen=KEY_BYTES)

    def hash(self, password: str) -> str:
        salt = os.urandom(SALT_BYTES)
        key = self._derive(password, salt, self.n, self.r, self.p)
        return f"{SCHEME}${self.n}${self.r}${self.p}${_b64(salt)}${_b64(key)}"

    def verify(self, password: str, stored: str) -> bool:
        try:
            scheme, n_s, r_s, p_s, salt_s, key_s = stored.split("$")
            n, r, p = int(n_s), int(r_s), int(p_s)
            salt, key = _unb64(salt_s), _unb64(key_s)
        except (ValueError, TypeError, AttributeError):  # AttributeError: a non-text row
            return False
        if scheme != SCHEME or not _params_ok(n, r, p) or len(key) != KEY_BYTES or len(salt) < SALT_BYTES:
            return False
        candidate = self._derive(password, salt, n, r, p)
        return hmac.compare_digest(candidate, key)

    def needs_rehash(self, stored: str) -> bool:
        try:
            scheme, n_s, r_s, p_s, *_ = stored.split("$")
            return scheme != SCHEME or (int(n_s), int(r_s), int(p_s)) < (self.n, self.r, self.p)
        except ValueError:
            return True

    def dummy_verify(self, password: str) -> None:
        """Burn the same work as a real check (unknown email at sign-in). The dummy row is random
        bytes, not a hash, so the first call costs no extra derivation (review M8, L2: hashing it
        lazily made the first unknown-email sign-in about twice as slow as a known one)."""
        if self._dummy is None:
            self._dummy = (f"{SCHEME}${self.n}${self.r}${self.p}$"
                           f"{_b64(os.urandom(SALT_BYTES))}${_b64(os.urandom(KEY_BYTES))}")
        self.verify(password, self._dummy)
