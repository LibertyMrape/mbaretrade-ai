"""Shared contract between the Data/ML layer (market/) and its consumers (advisory, logistics, API).

Frozen interface. Change it only through a new ADR.

Invariants:
- Prices are Decimal at <=2dp (ADR-0002); the ML internals may use floats, but every value
  crossing this contract is converted with quantize-to-cent *for display only*. A band is
  never used to move a price across the reservation limit (ADR-0001, ADR-0008).
- Currency is never converted (ADR-0003). A band is in the currency it was trained on.
- Nothing in this package reads, receives or returns the reservation price.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.domain.trading.money import Currency


class MarketDataError(ValueError):
    """Malformed dataset or an unsupported query (unknown commodity/market/currency)."""


@dataclass(frozen=True, slots=True)
class PriceObservation:
    """One cleaned row of the public price dataset."""

    observed_on: date
    market: str  # e.g. "Harare (Mbare)" as named in the source
    commodity: str  # normalised name, e.g. "maize grain (white)"
    unit: str  # normalised unit, e.g. "kg"
    currency: Currency
    price: Decimal  # per unit, <=2dp
    source: str  # dataset id / provenance tag


@dataclass(frozen=True, slots=True)
class FairPriceBand:
    """Advisory price range for a commodity at a market on a date. Not a limit, not a decision."""

    commodity: str
    market: str
    unit: str
    currency: Currency
    on: date
    low: Decimal
    mid: Decimal
    high: Decimal
    coverage: Decimal  # nominal coverage of [low, high], e.g. Decimal("0.80")
    model_version: str
    provenance: str  # dataset + licence tag shown to users

    def __post_init__(self) -> None:
        if not (self.low <= self.mid <= self.high):
            raise MarketDataError("band must satisfy low <= mid <= high")
        if self.low <= 0:
            raise MarketDataError("band prices must be positive")
        if not (Decimal("0") < self.coverage < Decimal("1")):
            raise MarketDataError("coverage must be in (0, 1)")
