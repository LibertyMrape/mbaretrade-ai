"""Input rules for email, display name and password (NIST SP 800-63B, contract v1.1).

Password: 12-128 characters after NFKC normalisation, not on the common-password list, not equal
to the email and not containing the email's local part. No composition rules, never truncated.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from .passwords import normalise

MIN_PASSWORD = 12
MAX_PASSWORD = 128
MAX_EMAIL = 254
MAX_DISPLAY_NAME = 60
# Local part of the email must be at least this long before "contains local part" applies,
# so a one-letter address like a@x.io doesn't forbid every password with an "a" in it.
MIN_LOCAL_PART_CHECK = 3

_EMAIL = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
                    r"[A-Za-z]{2,63}$")
_DATA = Path(__file__).with_name("data") / "common_passwords.txt"


class PolicyError(ValueError):
    """``reason`` is fixed, safe-to-display text; it never contains the input."""

    def __init__(self, field: str, reason: str) -> None:
        super().__init__(reason)
        self.field, self.reason = field, reason


@lru_cache(maxsize=1)
def common_passwords() -> frozenset[str]:
    lines = _DATA.read_text(encoding="utf-8").splitlines()
    return frozenset(line.strip().casefold() for line in lines if line.strip() and not line.startswith("#"))


def normalise_email(raw: str) -> str:
    email = raw.strip().lower()
    if not email or len(email) > MAX_EMAIL or not email.isascii() or not _EMAIL.fullmatch(email) or ".." in email:
        raise PolicyError("email", "Enter a valid email address.")
    return email


def validate_display_name(raw: str) -> str:
    name = raw.strip()
    if not (1 <= len(name) <= MAX_DISPLAY_NAME):
        raise PolicyError("display_name", f"Display name must be 1-{MAX_DISPLAY_NAME} characters.")
    if any(unicodedata.category(ch) in {"Cc", "Cf", "Zl", "Zp", "Cs", "Co", "Cn"} for ch in name):
        raise PolicyError("display_name", "Display name contains characters that are not allowed.")
    return name


def check_password(password: str, email: str) -> str:
    """Return the NFKC-normalised password or raise PolicyError(field="password")."""
    pw = normalise(password)
    if len(pw) < MIN_PASSWORD:
        raise PolicyError("password", f"Password must be at least {MIN_PASSWORD} characters.")
    if len(pw) > MAX_PASSWORD:
        raise PolicyError("password", f"Password must be at most {MAX_PASSWORD} characters.")
    folded = pw.casefold()
    if folded in common_passwords():
        raise PolicyError("password", "This password is too common. Choose a less predictable one.")
    email_f = email.casefold()
    local = email_f.split("@", 1)[0]
    if folded == email_f or (len(local) >= MIN_LOCAL_PART_CHECK and local in folded):
        raise PolicyError("password", "Password must not contain your email address.")
    return pw
