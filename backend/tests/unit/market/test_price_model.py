"""Seam 2: app.market.model.fit / PriceModel.predict_band / evaluate.

Fixtures are hand-written series whose correct answers can be worked out on paper.
"""

from datetime import date
from decimal import Decimal

import pytest

pytest.importorskip("pandas", reason="needs the optional `ml` extra: pip install -e .[dev,ml]")
pytest.importorskip("sklearn", reason="needs the optional `ml` extra: pip install -e .[dev,ml]")

from app.domain.trading.money import Currency
from app.market.contracts import MarketDataError, PriceObservation
from app.market.data import PriceTable
from app.market.model import evaluate, fit, load_model, save_model


def _obs(on: date, price: str, commodity: str = "maize", market: str = "Mbare") -> PriceObservation:
    return PriceObservation(
        observed_on=on, market=market, commodity=commodity, unit="kg",
        currency=Currency.USD, price=Decimal(price), source="fixture",
    )


def _months(start_year: int, n: int) -> list[date]:
    return [date(start_year + (i // 12), i % 12 + 1, 15) for i in range(n)]


FLAT = PriceTable(observations=tuple(_obs(d, "1.00") for d in _months(2020, 24)))


def test_flat_history_gives_a_band_collapsed_on_that_price():
    model = fit(FLAT, model_version="test-v1")
    band = model.predict_band("maize", "Mbare", date(2022, 1, 15), Currency.USD)
    assert (band.low, band.mid, band.high) == (Decimal("1.00"), Decimal("1.00"), Decimal("1.00"))
    assert band.unit == "kg"
    assert band.currency is Currency.USD
    assert band.coverage == Decimal("0.80")
    assert band.model_version == "test-v1"
    assert band.on == date(2022, 1, 15)


@pytest.mark.parametrize(
    ("commodity", "market", "currency"),
    [
        ("sorghum", "Mbare", Currency.USD),  # unknown commodity
        ("maize", "Sakubva", Currency.USD),  # unknown market
        ("maize", "Mbare", Currency.ZIG),  # known currency, but no ZiG series was trained
        ("maize", "Mbare", "ZWL"),  # not a supported currency at all
    ],
)
def test_unknown_series_is_a_market_data_error(commodity, market, currency):
    model = fit(FLAT)
    with pytest.raises(MarketDataError):
        model.predict_band(commodity, market, date(2022, 1, 15), currency)


def test_date_before_any_history_is_a_market_data_error():
    model = fit(FLAT)
    with pytest.raises(MarketDataError):
        model.predict_band("maize", "Mbare", date(2020, 1, 15), Currency.USD)


def test_evaluate_computes_coverage_and_mape_on_a_time_holdout():
    # Train: 24 months at 1.00, so the learnt change is exactly zero and the band is [lag, lag].
    # Holdout from 2022-01 (one step ahead; lag = previous *actual*, known at forecast time):
    #   month  lag   actual  covered  |mid-actual|/actual
    #   Jan    1.00  1.00    yes      0
    #   Feb    1.00  1.00    yes      0
    #   Mar    1.00  2.00    no       0.5
    #   Apr    2.00  2.00    yes      0
    #   May    2.00  1.00    no       1.0
    # coverage = 3/5 = 0.6 ; MAPE = 1.5/5 = 0.3 ; naive last-value MAPE is the same 0.3.
    holdout = [_obs(date(2022, m, 15), p) for m, p in zip(range(1, 6), ["1.00", "1.00", "2.00", "2.00", "1.00"], strict=True)]
    table = PriceTable(observations=FLAT.observations + tuple(holdout))
    report = evaluate(table, cutoff=date(2022, 1, 1))
    assert report.n_test == 5
    assert report.n_train_rows == 23  # 24 training months, the first has no earlier price
    assert report.coverage == pytest.approx(0.6)
    assert report.mape_mid == pytest.approx(0.3)
    assert report.baseline_mape == pytest.approx(0.3)
    assert report.nominal_coverage == pytest.approx(0.8)


def test_evaluate_never_trains_on_the_holdout():
    # If holdout rows leaked into training, the 2.00 jumps would teach a non-zero change.
    # With no leakage the training targets are all zero, so every holdout band has zero width.
    holdout = [_obs(date(2022, m, 15), p) for m, p in zip(range(1, 7), ["3.00", "1.00"] * 3, strict=True)]
    table = PriceTable(observations=FLAT.observations + tuple(holdout))
    report = evaluate(table, cutoff=date(2022, 1, 1))
    assert report.mean_band_width_pct == pytest.approx(0.0)


# A hand-written irregular series (no simple pattern the momentum feature could memorise).
NOISY_PRICES = ["1.00", "1.10", "0.95", "1.05", "1.20", "1.00", "0.90", "1.15", "1.05", "0.98", "1.12", "1.03", "0.97", "1.18", "1.08", "0.92", "1.01", "1.22", "0.99", "1.06", "0.94", "1.11", "1.02", "1.16", "0.96", "1.09", "1.13", "0.93", "1.04", "1.19", "1.00", "0.91", "1.07", "1.14", "0.98", "1.21"]
NOISY = PriceTable(observations=tuple(_obs(d, p) for d, p in zip(_months(2020, 36), NOISY_PRICES, strict=True)))


def test_noisy_history_gives_an_ordered_band_with_real_width():
    band = fit(NOISY).predict_band("maize", "Mbare", date(2023, 1, 15), Currency.USD)
    assert band.low < band.mid < band.high
    # Month-to-month moves in the fixture span roughly -25%..+30%, so an 80% band around the
    # last price (1.21) must be several cents wide but stay within those extremes.
    assert Decimal("0.85") <= band.low < Decimal("1.21") < band.high <= Decimal("1.60")


def test_fitting_is_deterministic():
    a = fit(NOISY).predict_band("maize", "Mbare", date(2023, 1, 15), Currency.USD)
    b = fit(NOISY).predict_band("maize", "Mbare", date(2023, 1, 15), Currency.USD)
    assert a == b


def test_saved_model_reloads_with_identical_bands(tmp_path):
    model = fit(NOISY, model_version="persist-v1")
    path = save_model(model, tmp_path / "m.joblib")
    reloaded = load_model(path)
    on = date(2023, 1, 15)
    assert reloaded.predict_band("maize", "Mbare", on, Currency.USD) == model.predict_band("maize", "Mbare", on, Currency.USD)
    assert reloaded.model_version == "persist-v1"


def test_tampered_artifact_is_refused_before_loading(tmp_path):
    path = save_model(fit(FLAT), tmp_path / "m.joblib")
    path.write_bytes(path.read_bytes() + b"tampered")
    with pytest.raises(MarketDataError):
        load_model(path)
