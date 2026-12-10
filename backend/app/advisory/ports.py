"""The seam between consumers (advisory, logistics, SMS, HTTP API) and the market data/ML layer.

``MarketDataProvider`` is a Protocol so callers depend on behaviour, not on ``app.market``
internals. ``app.market.model.PriceModel`` already provides ``history`` and ``predict_band`` with
these signatures; ``PriceModelProvider`` adds ``catalogue``. Tests inject small in-memory providers.
Nothing crossing this seam carries a reservation price.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

from app.domain.trading.money import Currency
from app.market.contracts import FairPriceBand, PriceObservation

# A band anchored on data older than this is flagged, not quoted (SMS, HTTP API and the
# logistics planner use the same rule; see congestion_profile.json ``band_max_age_days``).
STALE_AFTER_DAYS = 45


@dataclass(frozen=True, slots=True)
class SeriesInfo:
    """One available price series: what can be asked for."""

    commodity: str
    market: str
    unit: str
    currency: Currency


class MarketDataProvider(Protocol):
    provenance: str  # dataset + licence tag shown to users

    def catalogue(self) -> Sequence[SeriesInfo]: ...

    def history(self, commodity: str, market: str, currency: Currency) -> Sequence[PriceObservation]:
        """Observed prices, oldest first. Raises ``MarketDataError`` for an unknown series."""
        ...

    def predict_band(self, commodity: str, market: str, on: date, currency: Currency) -> FairPriceBand:
        """Modelled band. Raises ``MarketDataError`` for an unknown series or unsupported date."""
        ...


class PriceModelProvider:
    """Adapter: a fitted ``app.market.model.PriceModel`` as a ``MarketDataProvider``."""

    def __init__(self, model: Any) -> None:
        self._model = model
        self.provenance: str = model.provenance

    def catalogue(self) -> Sequence[SeriesInfo]:
        return tuple(sorted((SeriesInfo(c, m, s.unit, cur) for (c, m, cur), s in self._model.series.items()),
                            key=lambda i: (i.commodity, i.market, i.currency.value)))

    def history(self, commodity: str, market: str, currency: Currency) -> Sequence[PriceObservation]:
        return self._model.history(commodity, market, currency)

    def predict_band(self, commodity: str, market: str, on: date, currency: Currency) -> FairPriceBand:
        return self._model.predict_band(commodity, market, on, currency)


class ServiceProvider:
    """Adapter over ``app.market.service`` (the Data/ML layer's read-only facade).

    The facade lists commodities and markets but not currencies/units, so the catalogue is built
    once by probing ``price_history`` for each currency (a probe failing with MarketDataError just
    means that series does not exist). Construction raises MarketDataError if the model artifact
    is missing, so callers can report the service as unavailable.
    """

    def __init__(self, service: Any) -> None:
        self._svc = service
        self.provenance = str(service.model_info().get("provenance", ""))
        self._catalogue: tuple[SeriesInfo, ...] | None = None

    def catalogue(self) -> Sequence[SeriesInfo]:
        from app.market.contracts import MarketDataError

        if self._catalogue is None:
            found = []
            for commodity in self._svc.list_commodities():
                for market in self._svc.list_markets(commodity):
                    for currency in Currency:
                        try:
                            history = self._svc.price_history(commodity, market, currency)
                        except MarketDataError:
                            continue
                        if history:
                            found.append(SeriesInfo(commodity, market, history[-1].unit, currency))
            self._catalogue = tuple(found)
        return self._catalogue

    def history(self, commodity: str, market: str, currency: Currency) -> Sequence[PriceObservation]:
        return self._svc.price_history(commodity, market, currency)

    def predict_band(self, commodity: str, market: str, on: date, currency: Currency) -> FairPriceBand:
        return self._svc.get_band(commodity, market, on, currency)
