"""scrypt hashing: format, parameters, constant-time verify, tamper resistance."""

import base64

import pytest

from app.auth import passwords as pw
from app.auth.config import AuthSettings
from app.auth.passwords import PasswordHasher
from tests.integration.auth_helpers import FAST_HASHER


def _parts(h):
    scheme, n, r, p, salt, key = h.split("$")
    pad = lambda s: s + "=" * (-len(s) % 4)  # noqa: E731
    return scheme, int(n), int(r), int(p), base64.urlsafe_b64decode(pad(salt)), base64.urlsafe_b64decode(pad(key))


def test_production_parameters_and_format():
    hasher = AuthSettings().hasher
    assert (hasher.n, hasher.r, hasher.p) == (2**15, 8, 3)
    h = hasher.hash("correct horse battery staple")  # real cost, once
    scheme, n, r, p, salt, key = _parts(h)
    assert (scheme, n, r, p) == ("scrypt", 2**15, 8, 3)
    assert len(salt) == 16 and len(key) == 32
    assert hasher.verify("correct horse battery staple", h)
    assert not hasher.verify("correct horse battery stapl", h)


def test_salts_are_unique_and_password_not_in_hash():
    a, b = FAST_HASHER.hash("same password here"), FAST_HASHER.hash("same password here")
    assert a != b
    assert "same password" not in a


def test_verify_uses_constant_time_compare(monkeypatch):
    calls = []
    real = pw.hmac.compare_digest
    monkeypatch.setattr(pw.hmac, "compare_digest", lambda x, y: calls.append(1) or real(x, y))
    h = FAST_HASHER.hash("abcdefghijklmnop")
    assert FAST_HASHER.verify("abcdefghijklmnop", h) and calls


def test_verify_reads_parameters_from_the_stored_hash():
    old = PasswordHasher(n=2**8, r=4, p=1).hash("a long enough password")
    assert FAST_HASHER.verify("a long enough password", old)
    assert FAST_HASHER.needs_rehash(old)
    assert not FAST_HASHER.needs_rehash(FAST_HASHER.hash("x"))


@pytest.mark.parametrize("stored", [
    "", "plain", "bcrypt$1$1$1$aa$bb", "scrypt$abc$8$1$aa$bb", "scrypt$1024$8$1$$",
    "scrypt$1000$8$1$AAAAAAAAAAAAAAAAAAAAAA$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",   # N not a power of 2
    "scrypt$4194304$8$1$AAAAAAAAAAAAAAAAAAAAAA$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",  # N too big (DoS)
    "scrypt$1024$64$1$AAAAAAAAAAAAAAAAAAAAAA$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",   # r too big
])
def test_malformed_or_hostile_hashes_never_verify(stored):
    assert FAST_HASHER.verify("anything at all", stored) is False


def test_tampered_key_fails():
    h = FAST_HASHER.hash("a long enough password")
    head, key = h.rsplit("$", 1)
    flipped = ("B" if key[0] != "B" else "C") + key[1:]
    assert not FAST_HASHER.verify("a long enough password", f"{head}${flipped}")


def test_unicode_is_nfkc_normalised():
    # U+FF21 FULLWIDTH A normalises to "A"; U+00C5 vs A + combining ring.
    h = FAST_HASHER.hash("\uff21bcdefghijkl\u00c5")
    assert FAST_HASHER.verify("Abcdefghijkl\u00c5", h)
    assert FAST_HASHER.verify("Abcdefghijkl" + "A\u030a", h)
    assert not FAST_HASHER.verify("abcdefghijkl\u00e5", h)  # case still matters


def test_long_passwords_are_not_truncated():
    base = "p" * 128
    h = FAST_HASHER.hash(base)
    assert not FAST_HASHER.verify(base[:-1], h)
    assert not FAST_HASHER.verify(base + "q", h)


@pytest.mark.parametrize("n,r,p", [(1000, 8, 1), (1, 8, 1), (2**21, 8, 1), (1024, 0, 1), (1024, 8, 0)])
def test_bad_parameters_rejected(n, r, p):
    with pytest.raises(ValueError):
        PasswordHasher(n=n, r=r, p=p)
