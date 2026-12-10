"""Read-only facade over the persisted fair-price model. Import this, not model.py.

Stable public signatures (do not change without telling the consumers: Backend/API, advisory):

    get_band(commodity: str, market: str, on: date, currency: Currency | str) -> FairPriceBand
    price_history(commodity: str, market: str, currency: Currency | str) -> tuple[PriceObservation, ...]
    list_commodities() -> tuple[str, ...]
    list_markets(commodity: str | None = None) -> tuple[str, ...]
    model_info() -> dict[str, object]       # model_version, provenance, trained_on, dataset_sha256
    reset_cache() -> None                   # tests / after retraining

Every function raises ``MarketDataError`` for an unknown commodity, market or currency, a date
with no earlier observation, or a missing/tampered model artifact. ``MarketDataError`` is a
``ValueError``; map it to a 4xx (bad query) or 503 (artifact missing) at the API layer.

Notes for consumers:
- Names are matched after trimming; commodity is case-insensitive (``"Maize"`` == ``"maize"``);
  market uses the source spelling (``"Mbare"``).
- A band is advice in the series' own currency. It is never converted (ADR-0003) and must never
  be used to move a price across a reservation limit (ADR-0001). Nothing here reads the limit.
- A band is anchored on the series' last observation *before* ``on``. Check
  ``price_history(...)[-1].observed_on`` to show users how old that anchor is: some series end
  years before today (WFP USD data for Mbare stops in July 2017).
- The artifact is ``data/wfp/models/price_model.joblib`` (override with the
  ``MBARETRADE_PRICE_MODEL`` environment variable). ``data/`` is git-ignored, so build it with
  ``cd backend && python -m app.market.train`` after fetching the dataset (see data/wfp/SOURCE.md).
"""

from __future__ import annotations

import os
from datetime import date
from functools import lru_cache
from pathlib import Path

from app.domain.trading.money import Currency
from app.market.contracts import FairPriceBand, PriceObservation
from app.market.model import PriceModel, load_model

ENV_MODEL_PATH = "MBARETRADE_PRICE_MODEL"
DEFAULT_MODEL_PATH = Path(__file__).resolve().parents[3] / "data" / "wfp" / "models" / "price_model.joblib"


@lru_cache(maxsize=1)
def _model() -> PriceModel:
    return load_model(Path(os.environ.get(ENV_MODEL_PATH) or DEFAULT_MODEL_PATH))


def reset_cache() -> None:
    _model.cache_clear()


def get_band(commodity: str, market: str, on: date, currency: Currency | str) -> FairPriceBand:
    return _model().predict_band(commodity, market, on, currency)


def price_history(commodity: str, market: str, currency: Currency | str) -> tuple[PriceObservation, ...]:
    return _model().history(commodity, market, currency)


def list_commodities() -> tuple[str, ...]:
    return _model().commodities


def list_markets(commodity: str | None = None) -> tuple[str, ...]:
    model = _model()
    if commodity is None:
        return model.markets
    wanted = " ".join(commodity.split()).lower()
    return tuple(sorted({k[1] for k in model.series if k[0] == wanted}))


def model_info() -> dict[str, object]:
    model = _model()
    return {
        "model_version": model.model_version,
        "provenance": model.provenance,
        "trained_on": tuple(d.isoformat() for d in model.trained_on),
        "dataset_sha256": model.metadata.get("dataset_sha256"),
        "nominal_coverage": "0.80",
    }
