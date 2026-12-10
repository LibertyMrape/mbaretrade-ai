"""Monetary primitives. All money is Decimal; binary floats are rejected at the boundary.

Precision rule (ADR-0002): prices are expressed to at most 2 decimal places (cents).
Values with more precision are *rejected*, never rounded, because rounding before a
reservation check could silently move a price across the limit.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from enum import Enum

CENT = Decimal("0.01")
MAX_PRICE_DP = 2


class MoneyError(ValueError):
    """Raised for malformed or out-of-policy monetary input."""


class Currency(str, Enum):
    USD = "USD"
    ZIG = "ZiG"

    @classmethod
    def parse(cls, raw: str) -> Currency:
        if not isinstance(raw, str):
            raise MoneyError("currency must be text")
        key = raw.strip().upper()
        aliases = {
            "USD": cls.USD,
            "US$": cls.USD,
            "US DOLLAR": cls.USD,
            "US DOLLARS": cls.USD,
            "ZIG": cls.ZIG,
            "ZWG": cls.ZIG,  # ISO 4217 code for ZiG
        }
        try:
            return aliases[key]
        except KeyError:
            raise MoneyError(f"unknown currency: {raw!r}") from None


def to_price(value: object) -> Decimal:
    """Parse a unit price. Accepts str/int/Decimal; rejects float, NaN, <=0, >2dp."""
    if isinstance(value, (bool, float)):
        raise MoneyError("prices must not be binary floats; pass str or Decimal")
    try:
        price = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, TypeError):
        raise MoneyError(f"not a number: {value!r}") from None
    if not price.is_finite():
        raise MoneyError("price must be finite")
    if price <= 0:
        raise MoneyError("price must be positive")
    exponent = price.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -MAX_PRICE_DP:
        # Allow trailing zeros like 12.500 by normalising first.
        normalised = price.normalize()
        n_exp = normalised.as_tuple().exponent
        if isinstance(n_exp, int) and n_exp < -MAX_PRICE_DP:
            raise MoneyError("price has more than 2 decimal places")
        price = normalised
    try:
        return price.quantize(CENT)
    except InvalidOperation:  # magnitude beyond Decimal context precision
        raise MoneyError("price is out of range") from None
