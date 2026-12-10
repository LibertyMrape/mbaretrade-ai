"""Seam 1: app.market.data.load_prices. Expected values are worked by hand from fixtures/prices_small.csv."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

pytest.importorskip("pandas", reason="needs the optional `ml` extra: pip install -e .[dev,ml]")

from app.domain.trading.money import Currency
from app.market.contracts import MarketDataError, PriceObservation
from app.market.data import load_prices

FIXTURE = Path(__file__).parent / "fixtures" / "prices_small.csv"


def test_valid_row_becomes_a_normalised_observation():
    table = load_prices(FIXTURE)
    first = table.observations[0]
    assert first == PriceObservation(
        observed_on=date(2020, 1, 15),
        market="Mbare",
        commodity="maize",
        unit="kg",
        currency=Currency.USD,
        price=Decimal("0.30"),
        source="wfp_food_prices_zwe",
    )


def test_bad_rows_are_excluded_with_counted_reasons():
    # Worked by hand over the 11 fixture rows: rows 1, 8, 9 and 10 survive.
    table = load_prices(FIXTURE)
    assert table.rows_read == 11
    assert len(table.observations) == 4
    assert table.excluded == {
        "unsupported_currency": 1,  # ZWL is not a tradeable currency (ADR-0003: never converted)
        "bad_price": 2,  # "abc" and "-1"
        "missing_field": 1,  # empty market
        "bad_date": 1,  # 2020-13-45
        "duplicate": 1,  # exact repeat of row 1's key
        "non_retail": 1,  # Wholesale price type
    }


def test_units_names_and_prices_are_normalised_without_converting_currency():
    obs = load_prices(FIXTURE).observations
    as_tuples = [(o.observed_on, o.market, o.commodity, o.unit, o.currency, o.price) for o in obs]
    assert as_tuples == [
        (date(2020, 1, 15), "Mbare", "maize", "kg", Currency.USD, Decimal("0.30")),
        (date(2020, 1, 15), "Mbare", "oil (vegetable)", "l", Currency.USD, Decimal("1.50")),
        # 0.845 -> 0.84 under round-half-even (public observation, not a binding price)
        (date(2020, 1, 15), "Mbare", "toothpaste", "100 ml", Currency.USD, Decimal("0.84")),
        (date(2020, 2, 15), "Mbare", "maize", "kg", Currency.USD, Decimal("0.32")),
    ]
    assert all(o.price.as_tuple().exponent == -2 for o in obs)


def test_file_without_required_columns_is_rejected(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("date,market\n2020-01-15,Mbare\n", encoding="utf-8")
    with pytest.raises(MarketDataError):
        load_prices(bad)


def test_missing_file_is_a_market_data_error(tmp_path):
    with pytest.raises(MarketDataError):
        load_prices(tmp_path / "nope.csv")


def test_prices_far_from_the_series_median_are_excluded_as_outliers():
    # One maize/kg/USD series of nine prices. Median = 0.30, so the kept range is [0.075, 1.20].
    #   1.20 = exactly 4x median  -> kept      1.21 -> excluded (just outside)
    #   0.08 >= median/4          -> kept      0.07 -> excluded (just outside)
    table = load_prices(Path(__file__).parent / "fixtures" / "prices_outliers.csv")
    kept = sorted(o.price for o in table.observations)
    assert kept == [Decimal(p) for p in ("0.08", "0.28", "0.29", "0.30", "0.31", "0.32", "1.20")]
    assert table.excluded == {"price_outlier": 2}
