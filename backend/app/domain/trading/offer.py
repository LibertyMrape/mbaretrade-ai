"""Typed trade terms. An Offer is always a *unit* price plus quantity; totals are derived."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .money import CENT, Currency, MoneyError, to_price


@dataclass(frozen=True)
class Offer:
    unit_price: Decimal
    currency: Currency
    quantity: int
    unit: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "unit_price", to_price(self.unit_price))
        if not isinstance(self.currency, Currency):
            raise MoneyError("currency must be a Currency")
        if isinstance(self.quantity, bool) or not isinstance(self.quantity, int):
            raise MoneyError("quantity must be a whole number")
        if self.quantity < 1:
            raise MoneyError("quantity must be at least 1")
        if not self.unit or not self.unit.strip():
            raise MoneyError("unit is required")

    @property
    def total(self) -> Decimal:
        return (self.unit_price * self.quantity).quantize(CENT)

    def same_terms(self, other: Offer) -> bool:
        return (
            self.unit_price == other.unit_price
            and self.currency is other.currency
            and self.quantity == other.quantity
            and normalise_unit(self.unit) == normalise_unit(other.unit)
        )


def normalise_unit(unit: str) -> str:
    return " ".join(unit.lower().replace("-", " ").split())
