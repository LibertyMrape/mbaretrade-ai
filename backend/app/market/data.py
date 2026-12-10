"""Seam 1: load the public WFP price CSV into cleaned PriceObservation records.

Public API:
    load_prices(path, *, source="wfp_food_prices_zwe") -> PriceTable

The CSV is untrusted public data. It is read with pandas as text only (dtype=str); nothing in it
is evaluated or executed, and values are validated field by field.

Cleaning rules:
- commodity and unit are normalised (trimmed, whitespace collapsed, lower case); market keeps the
  source spelling, trimmed.
- Currency is kept as given and mapped through ``Currency.parse``. Rows in any other currency
  (notably ZWL, the pre-2024 Zimbabwe dollar) are excluded as ``unsupported_currency``. Nothing is
  ever converted (ADR-0003).
- Prices are quantised to cents with ROUND_HALF_EVEN. This is deliberate and differs from
  ``to_price`` (ADR-0002), which rejects >2dp: ADR-0002 protects *binding* decisions against a
  reservation limit, whereas these are public market observations used only for advice.
- Only Retail prices are kept, so retail and wholesale levels are never mixed.
- Exact repeats of (date, market, commodity, unit, currency) keep the first row.
- Robust outlier rule: a price more than OUTLIER_FACTOR (4x) above, or below 1/4 of, the median
  of its (commodity, unit, currency) group across the whole file is excluded as
  ``price_outlier``. The bounds are inclusive (exactly 4x is kept). Motivation: from March to
  December 2024 the WFP file has a second cluster of "USD" prices about 10x the rest (e.g.
  vegetable oil 1.09 vs 15.42 per litre in the same month), consistent with ZiG values tagged as
  USD. They are excluded, never relabelled or converted. The rule suits USD (dollarised, stable
  prices); a fast-inflating currency series would need it revisited.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from pathlib import Path

import pandas as pd

from app.domain.trading.money import CENT, Currency, MoneyError
from app.market.contracts import MarketDataError, PriceObservation

DEFAULT_SOURCE = "wfp_food_prices_zwe"
REQUIRED_COLUMNS = ("date", "market", "commodity", "unit", "pricetype", "currency", "price")
OUTLIER_FACTOR = Decimal(4)
_WS = re.compile(r"\s+")


@dataclass(frozen=True, slots=True)
class PriceTable:
    """Cleaned observations plus an account of what was dropped and why."""

    observations: tuple[PriceObservation, ...]
    rows_read: int = 0
    excluded: Mapping[str, int] = field(default_factory=dict)
    source: str = DEFAULT_SOURCE


def _norm(text: str) -> str:
    return _WS.sub(" ", text).strip()


def _parse_price(raw: str) -> Decimal | None:
    try:
        value = Decimal(raw.strip())
    except InvalidOperation:
        return None
    if not value.is_finite() or value <= 0:
        return None
    quantised = value.quantize(CENT, rounding=ROUND_HALF_EVEN)
    return quantised if quantised > 0 else None


def _drop_outliers(observations: list[PriceObservation], excluded: Counter[str]) -> list[PriceObservation]:
    groups: dict[tuple[str, str, Currency], list[Decimal]] = {}
    for o in observations:
        groups.setdefault((o.commodity, o.unit, o.currency), []).append(o.price)
    medians = {k: statistics.median(v) for k, v in groups.items()}
    kept = []
    for o in observations:
        median = medians[(o.commodity, o.unit, o.currency)]
        if o.price > median * OUTLIER_FACTOR or o.price < median / OUTLIER_FACTOR:
            excluded["price_outlier"] += 1
        else:
            kept.append(o)
    return kept


def load_prices(path: str | Path, *, source: str = DEFAULT_SOURCE) -> PriceTable:
    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as exc:
        raise MarketDataError(f"cannot read price dataset: {type(exc).__name__}") from None
    missing = [c for c in REQUIRED_COLUMNS if c not in frame.columns]
    if missing:
        raise MarketDataError(f"price dataset is missing columns: {missing}")

    excluded: Counter[str] = Counter()
    seen: set[tuple[date, str, str, str, Currency]] = set()
    observations: list[PriceObservation] = []
    for row in frame[list(REQUIRED_COLUMNS)].to_dict("records"):
        if row["date"].startswith("#"):  # HXL hashtag row in some HDX exports
            excluded["hxl_tag_row"] += 1
            continue
        market, commodity, unit = _norm(row["market"]), _norm(row["commodity"]).lower(), _norm(row["unit"]).lower()
        if not (market and commodity and unit):
            excluded["missing_field"] += 1
            continue
        try:
            observed_on = date.fromisoformat(row["date"].strip())
        except ValueError:
            excluded["bad_date"] += 1
            continue
        if _norm(row["pricetype"]).lower() != "retail":
            excluded["non_retail"] += 1
            continue
        try:
            currency = Currency.parse(row["currency"])
        except MoneyError:
            excluded["unsupported_currency"] += 1
            continue
        price = _parse_price(row["price"])
        if price is None:
            excluded["bad_price"] += 1
            continue
        key = (observed_on, market, commodity, unit, currency)
        if key in seen:
            excluded["duplicate"] += 1
            continue
        seen.add(key)
        observations.append(
            PriceObservation(
                observed_on=observed_on,
                market=market,
                commodity=commodity,
                unit=unit,
                currency=currency,
                price=price,
                source=source,
            )
        )
    observations = _drop_outliers(observations, excluded)
    return PriceTable(
        observations=tuple(observations), rows_read=len(frame), excluded=dict(excluded), source=source
    )
