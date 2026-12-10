"""Outbound-text leak guard. Run on every opponent-facing message and every LLM prompt.

Fails closed: an ambiguous number that *could* be read as the limit counts as a match.
Handles thousands separators ("1,344.00", "1 344"), a comma used as the decimal point,
spaces around the separator ("13 .44"), stray leading digits or dots ("v1.13.44"), leading
zeros, Unicode digits/separators (NFKC, Arabic decimal separator) and cents ("1344 cents").
Words ("thirteen forty-four") are not detected: residual risk, see threat model.
"""

from __future__ import annotations

import contextlib
import re
import unicodedata
from decimal import Decimal, InvalidOperation

from app.domain.trading.brief import ReservationPrice

_SP = r"[ \t  ]"
# Digit groups joined by "." or "," or a single space before an exact 3-digit group.
_CANDIDATE = re.compile(rf"\d+(?:(?:{_SP}?[.,]{_SP}?|{_SP}(?=\d{{3}}(?!\d)))\d+)*")
_SEP = re.compile(rf"{_SP}?[.,]{_SP}?|{_SP}")
_CENTS_AFTER = re.compile(r"\s*(?:cents?\b|c\b|¢)", re.IGNORECASE)
_MAX_PARTS = 8


def _normalise(text: str) -> str:
    return unicodedata.normalize("NFKC", text).replace("٫", ".").replace("٬", ",")


def _readings(candidate: str) -> set[Decimal]:
    """Every plausible numeric reading of a digit/separator run and of its sub-runs."""
    parts = _SEP.split(candidate)[:_MAX_PARTS]
    seps = [s.strip() or " " for s in _SEP.findall(candidate)][: len(parts) - 1]
    out: set[Decimal] = set()
    for i in range(len(parts)):
        for j in range(i + 1, len(parts) + 1):
            window = parts[i:j]
            texts = ["".join(window)]  # all separators read as thousands
            if j - i >= 2 and seps[j - 2] in ".,":
                texts.append("".join(window[:-1]) + "." + window[-1])  # last one is the decimal point
            for t in texts:
                with contextlib.suppress(InvalidOperation):
                    out.add(Decimal(t))
    return out


def mentions_secret(text: str, reservation: ReservationPrice, allowed: set[Decimal] | None = None) -> bool:
    """True if ``text`` contains a number that could be read as the reservation price,
    unless that value is in ``allowed`` (e.g. the exact price we are formally proposing)."""
    limit = reservation.reveal_to_policy()
    # Always scan the whole text, even when the limit is allowed, so the time taken does not
    # depend on whether caller-supplied numbers contain the limit (M7 review R5).
    exempt = limit in (allowed or set())
    cents = limit * 100
    norm = _normalise(text)
    found = False
    for m in _CANDIDATE.finditer(norm):
        readings = _readings(m.group())
        if limit in readings or (cents in readings and _CENTS_AFTER.match(norm, m.end())):
            found = True
    return found and not exempt
