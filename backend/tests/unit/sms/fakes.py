"""A small in-memory ``MarketDataProvider`` (the real seam; no internals are mocked)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.advisory.ports import SeriesInfo
from app.domain.trading.money import Currency
from app.market.contracts import FairPriceBand, MarketDataError, PriceObservation

MAIZE = SeriesInfo("maize grain (white)", "Harare (Mbare)", "kg", Currency.USD)
MAIZE_MEAL = SeriesInfo("maize meal", "Harare (Mbare)", "kg", Currency.USD)
TOMATO_ZIG = SeriesInfo("tomatoes", "Harare (Mbare)", "kg", Currency.ZIG)
BEANS_BYO = SeriesInfo("beans (sugar)", "Bulawayo", "kg", Currency.USD)


class FakeProvider:
    def __init__(self, series=(MAIZE, MAIZE_MEAL, TOMATO_ZIG, BEANS_BYO), band_fails: bool = False,
                 provenance: str = "WFP", history_dates=(date(2026, 10, 15), date(2026, 11, 15))) -> None:
        self.series = tuple(series)
        self.history_dates = history_dates
        self.band_fails = band_fails
        self.provenance = provenance
        self.calls: list[tuple] = []

    def _find(self, commodity, market, currency) -> SeriesInfo:
        for s in self.series:
            if (s.commodity, s.market, s.currency) == (commodity, market, currency):
                return s
        raise MarketDataError("unknown series")

    def catalogue(self):
        return self.series

    def history(self, commodity, market, currency):
        s = self._find(commodity, market, currency)
        self.calls.append(("history", commodity, market, currency))
        first, last = self.history_dates
        return (
            PriceObservation(first, s.market, s.commodity, s.unit, s.currency, Decimal("0.41"), "wfp"),
            PriceObservation(last, s.market, s.commodity, s.unit, s.currency, Decimal("0.45"), "wfp"),
        )

    def predict_band(self, commodity, market, on, currency):
        s = self._find(commodity, market, currency)
        self.calls.append(("band", commodity, market, on, currency))
        if self.band_fails:
            raise MarketDataError("no history before that date")
        return FairPriceBand(s.commodity, s.market, s.unit, s.currency, on, Decimal("0.40"), Decimal("0.45"),
                             Decimal("0.52"), Decimal("0.80"), "fake-1", self.provenance)


# Names and shape as served by app.market.service (WFP Zimbabwe): market "Mbare", USD only at Mbare
# (ZiG queries raise MarketDataError), and USD series that end in July 2017.
WFP_SERIES = (
    SeriesInfo("maize", "Mbare", "kg", Currency.USD),
    SeriesInfo("maize meal (white, roller)", "Mbare", "kg", Currency.USD),
    SeriesInfo("beans", "Mbare", "kg", Currency.USD),
    SeriesInfo("maize", "Bulawayo", "kg", Currency.USD),
)
WFP_HISTORY = (date(2017, 6, 15), date(2017, 7, 15))
WFP_PROVENANCE = "WFP VAM food prices, Zimbabwe (HDX), CC BY-IGO"


def wfp_like_provider(**kw) -> FakeProvider:
    kw.setdefault("series", WFP_SERIES)
    kw.setdefault("history_dates", WFP_HISTORY)
    kw.setdefault("provenance", WFP_PROVENANCE)
    return FakeProvider(**kw)
