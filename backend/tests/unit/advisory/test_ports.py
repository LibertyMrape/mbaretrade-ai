"""``PriceModelProvider`` adapts the Data/ML layer's fitted PriceModel to the MarketDataProvider seam."""

from datetime import date
from decimal import Decimal

import pytest

from app.advisory.ports import PriceModelProvider, SeriesInfo
from app.domain.trading.money import Currency
from app.market.contracts import FairPriceBand, PriceObservation

pytest.importorskip("sklearn")  # the model needs the optional ML extra
from app.market.data import PriceTable  # noqa: E402
from app.market.model import fit  # noqa: E402


def _table() -> PriceTable:
    obs = tuple(
        PriceObservation(date(2025, m, 15), "Harare (Mbare)", "maize grain (white)", "kg", Currency.USD,
                         Decimal("0.40") + Decimal(m) / 100, "test")
        for m in range(1, 13)
    )
    return PriceTable(observations=obs, rows_read=len(obs))


def test_price_model_is_usable_through_the_provider_seam():
    provider = PriceModelProvider(fit(_table(), model_version="t1", provenance="test data"))
    assert list(provider.catalogue()) == [SeriesInfo("maize grain (white)", "Harare (Mbare)", "kg", Currency.USD)]
    history = provider.history("maize grain (white)", "Harare (Mbare)", Currency.USD)
    assert len(history) == 12 and history[-1].price == Decimal("0.52")
    band = provider.predict_band("maize grain (white)", "Harare (Mbare)", date(2026, 1, 15), Currency.USD)
    assert isinstance(band, FairPriceBand)
    assert band.currency is Currency.USD and band.model_version == "t1"
