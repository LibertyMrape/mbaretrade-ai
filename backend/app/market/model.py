"""Seam 2: fair-price band model over public market observations.

Public API:
    fit(table, *, model_version=..., provenance=..., random_state=0) -> PriceModel
    PriceModel.predict_band(commodity, market, on, currency) -> FairPriceBand
    evaluate(table, *, cutoff=None, holdout_fraction=0.2, ...) -> EvaluationReport
    save_model(model, path) -> Path ; load_model(path) -> PriceModel  (sha256-checked)

Approach. One pooled model across all series, where a series is (commodity, market, currency).
Target: log change from the series' last observed price, r = log(price) - log(lag1). Three
HistGradientBoostingRegressor models with pinball (quantile) loss predict q10, q50 and q90 of r,
so the band is lag1 * exp(q) with a nominal 80% coverage. Features: commodity, market and
currency (categorical), month seasonality (sin/cos), months since the last observation,
short-term momentum (log lag1 vs. mean of the last three prices), log price level and calendar
time. Fixed seeds and no early stopping make fitting deterministic.

Money. Model internals use floats. Every value that crosses the contract is a Decimal quantised
to cents (ROUND_HALF_EVEN), for display only. A band is advice, never a limit or decision, and
nothing here reads or receives the reservation price. Currency is never converted (ADR-0003):
a band is in the currency of the series it was trained on.
"""

from __future__ import annotations

import hashlib
import json
import math
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

from app.domain.trading.money import CENT, Currency, MoneyError
from app.market.contracts import FairPriceBand, MarketDataError, PriceObservation
from app.market.data import PriceTable

QUANTILES = (0.10, 0.50, 0.90)
NOMINAL_COVERAGE = Decimal("0.80")
DEFAULT_MODEL_VERSION = "wfp-zwe-hgbq-v1"
DEFAULT_PROVENANCE = "WFP VAM food prices, Zimbabwe (HDX), CC BY-IGO"
_MOMENTUM_WINDOW = 3
_DAYS_PER_MONTH = 30.4375

SeriesKey = tuple[str, str, Currency]  # (commodity, market, currency)


@dataclass(frozen=True, slots=True)
class _Series:
    unit: str
    dates: tuple[date, ...]
    prices: tuple[Decimal, ...]


def _series_from(observations: tuple[PriceObservation, ...]) -> dict[SeriesKey, _Series]:
    grouped: dict[SeriesKey, list[PriceObservation]] = defaultdict(list)
    for obs in observations:
        grouped[(obs.commodity, obs.market, obs.currency)].append(obs)
    series: dict[SeriesKey, _Series] = {}
    for key, rows in grouped.items():
        rows.sort(key=lambda o: o.observed_on)
        units = {o.unit for o in rows}
        if len(units) != 1:
            raise MarketDataError(f"series {key[0]!r}/{key[1]!r} mixes units {sorted(units)}")
        series[key] = _Series(
            unit=rows[0].unit,
            dates=tuple(o.observed_on for o in rows),
            prices=tuple(o.price for o in rows),
        )
    return series


def _row_features(
    codes: tuple[int, int, int], dates: tuple[date, ...], prices: tuple[Decimal, ...], upto: int, on: date
) -> list[float] | None:
    """Features for predicting the price on `on` from history[:upto] (strictly earlier). None if no history."""
    if upto <= 0:
        return None
    lag1 = float(prices[upto - 1])
    window = [float(p) for p in prices[max(0, upto - _MOMENTUM_WINDOW) : upto]]
    gap_months = (on - dates[upto - 1]).days / _DAYS_PER_MONTH
    angle = 2 * math.pi * (on.month - 1) / 12
    return [
        float(codes[0]),
        float(codes[1]),
        float(codes[2]),
        math.sin(angle),
        math.cos(angle),
        gap_months,
        math.log(lag1) - math.log(sum(window) / len(window)),
        math.log(lag1),
        on.year + (on.month - 1) / 12,
    ]


_CATEGORICAL = [True, True, True, False, False, False, False, False, False]


def _quantise(value: float) -> Decimal:
    return Decimal(repr(value)).quantize(CENT, rounding=ROUND_HALF_EVEN)


@dataclass(slots=True)
class PriceModel:
    """A fitted band model plus the public history it predicts from. Pickle-safe."""

    model_version: str
    provenance: str
    commodities: tuple[str, ...]
    markets: tuple[str, ...]
    currencies: tuple[Currency, ...]
    series: dict[SeriesKey, _Series]
    regressors: tuple[HistGradientBoostingRegressor, ...]
    trained_on: tuple[date, date]
    n_train_rows: int
    metadata: dict[str, object] = field(default_factory=dict)

    def _codes(self, commodity: str, market: str, currency: Currency) -> tuple[int, int, int]:
        try:
            return (
                self.commodities.index(commodity),
                self.markets.index(market),
                self.currencies.index(currency),
            )
        except ValueError:
            raise MarketDataError("unknown commodity, market or currency") from None

    def _resolve(self, commodity: str, market: str, currency: Currency | str) -> tuple[SeriesKey, _Series]:
        try:
            cur = currency if isinstance(currency, Currency) else Currency.parse(currency)
        except MoneyError:
            raise MarketDataError("unsupported currency") from None
        key = (" ".join(commodity.split()).lower(), " ".join(market.split()), cur)
        if key[0] not in self.commodities:
            raise MarketDataError(f"unknown commodity: {commodity!r}")
        if key[1] not in self.markets:
            raise MarketDataError(f"unknown market: {market!r}")
        if key not in self.series:
            raise MarketDataError("no price history for that commodity, market and currency")
        return key, self.series[key]

    def _predict_rows(self, features: list[list[float]]) -> np.ndarray:
        x = np.asarray(features, dtype=float)
        preds = np.column_stack([reg.predict(x) for reg in self.regressors])
        return np.sort(preds, axis=1)  # guard against quantile crossing

    def predict_band(self, commodity: str, market: str, on: date, currency: Currency | str) -> FairPriceBand:
        key, s = self._resolve(commodity, market, currency)
        upto = bisect_left(s.dates, on)
        feats = _row_features(self._codes(*key), s.dates, s.prices, upto, on)
        if feats is None:
            raise MarketDataError("no price history before that date")
        q_low, q_mid, q_high = self._predict_rows([feats])[0]
        lag1 = float(s.prices[upto - 1])
        low, mid, high = (max(CENT, _quantise(lag1 * math.exp(q))) for q in (q_low, q_mid, q_high))
        return FairPriceBand(
            commodity=key[0],
            market=key[1],
            unit=s.unit,
            currency=key[2],
            on=on,
            low=low,
            mid=mid,
            high=high,
            coverage=NOMINAL_COVERAGE,
            model_version=self.model_version,
            provenance=self.provenance,
        )

    def history(self, commodity: str, market: str, currency: Currency | str) -> tuple[PriceObservation, ...]:
        key, s = self._resolve(commodity, market, currency)
        return tuple(
            PriceObservation(
                observed_on=d, market=key[1], commodity=key[0], unit=s.unit,
                currency=key[2], price=p, source=self.provenance,
            )
            for d, p in zip(s.dates, s.prices, strict=True)
        )


def _training_matrix(
    series: dict[SeriesKey, _Series], codes_for, keep=lambda d: True
) -> tuple[list[list[float]], list[float]]:
    xs: list[list[float]] = []
    ys: list[float] = []
    for key in sorted(series, key=lambda k: (k[0], k[1], k[2].value)):
        s = series[key]
        codes = codes_for(key)
        for i in range(1, len(s.dates)):
            if not keep(s.dates[i]):
                continue
            feats = _row_features(codes, s.dates, s.prices, i, s.dates[i])
            xs.append(feats)  # type: ignore[arg-type]
            ys.append(math.log(float(s.prices[i])) - math.log(float(s.prices[i - 1])))
    return xs, ys


def _new_regressor(quantile: float, random_state: int) -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(
        loss="quantile",
        quantile=quantile,
        learning_rate=0.05,
        max_iter=300,
        max_leaf_nodes=15,
        min_samples_leaf=20,
        l2_regularization=1.0,
        categorical_features=_CATEGORICAL,
        early_stopping=False,
        random_state=random_state,
    )


def fit(
    table: PriceTable,
    *,
    model_version: str = DEFAULT_MODEL_VERSION,
    provenance: str = DEFAULT_PROVENANCE,
    random_state: int = 0,
) -> PriceModel:
    """Fit q10/q50/q90 models on every observation that has an earlier one in its series."""
    if not table.observations:
        raise MarketDataError("cannot fit on an empty table")
    series = _series_from(table.observations)
    commodities = tuple(sorted({k[0] for k in series}))
    markets = tuple(sorted({k[1] for k in series}))
    currencies = tuple(sorted({k[2] for k in series}, key=lambda c: c.value))
    if max(len(commodities), len(markets)) > 255:
        raise MarketDataError("too many categories for the model")

    def codes_for(key: SeriesKey) -> tuple[int, int, int]:
        return (commodities.index(key[0]), markets.index(key[1]), currencies.index(key[2]))

    xs, ys = _training_matrix(series, codes_for)
    if not xs:
        raise MarketDataError("no series has two or more observations to learn from")
    x, y = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
    regressors = tuple(_new_regressor(q, random_state).fit(x, y) for q in QUANTILES)
    all_dates = [o.observed_on for o in table.observations]
    return PriceModel(
        model_version=model_version,
        provenance=provenance,
        commodities=commodities,
        markets=markets,
        currencies=currencies,
        series=series,
        regressors=regressors,
        trained_on=(min(all_dates), max(all_dates)),
        n_train_rows=len(xs),
    )


@dataclass(frozen=True, slots=True)
class SliceMetrics:
    n: int
    mape_mid: float
    coverage: float
    baseline_mape: float


@dataclass(frozen=True, slots=True)
class EvaluationReport:
    """Time-based holdout result. Model is fit on rows before `cutoff`, scored on rows on/after it.

    Scoring is one step ahead: each holdout row is predicted from the series' previous *actual*
    observation (known at forecast time), with model parameters learnt from training rows only.
    The naive baseline predicts that previous observation unchanged.
    """

    cutoff: date
    n_train_rows: int
    n_test: int
    n_skipped: int  # holdout rows with no earlier price in the series, or a series unseen in training
    nominal_coverage: float
    coverage: float  # share of holdout prices inside [low, high]
    mape_mid: float
    baseline_mape: float
    mean_band_width_pct: float  # mean of (high - low) / mid
    by_commodity: dict[str, SliceMetrics] = field(default_factory=dict)


def _default_cutoff(table: PriceTable, holdout_fraction: float) -> date:
    if not 0 < holdout_fraction < 1:
        raise MarketDataError("holdout_fraction must be in (0, 1)")
    ordered = sorted(o.observed_on for o in table.observations)
    return ordered[int(len(ordered) * (1 - holdout_fraction))]


def evaluate(
    table: PriceTable,
    *,
    cutoff: date | None = None,
    holdout_fraction: float = 0.2,
    random_state: int = 0,
) -> EvaluationReport:
    """Fit on observations before `cutoff` and score band coverage and MAPE on the rest."""
    if not table.observations:
        raise MarketDataError("cannot evaluate an empty table")
    cut = cutoff or _default_cutoff(table, holdout_fraction)
    train = PriceTable(observations=tuple(o for o in table.observations if o.observed_on < cut))
    model = fit(train, model_version="evaluation", random_state=random_state)
    full = _series_from(table.observations)

    rows: list[tuple[str, float, float, float, float, float]] = []  # commodity, actual, low, mid, high, lag
    feats: list[list[float]] = []
    skipped = 0
    for key in sorted(full, key=lambda k: (k[0], k[1], k[2].value)):
        s = full[key]
        for i, d in enumerate(s.dates):
            if d < cut:
                continue
            if i == 0 or key not in model.series:
                skipped += 1
                continue
            feats.append(_row_features(model._codes(*key), s.dates, s.prices, i, d))  # type: ignore[arg-type]
            rows.append((key[0], float(s.prices[i]), 0.0, 0.0, 0.0, float(s.prices[i - 1])))
    if not rows:
        raise MarketDataError("holdout has no scorable rows")

    preds = model._predict_rows(feats)
    scored = []
    for (commodity, actual, _, _, _, lag), (ql, qm, qh) in zip(rows, preds, strict=True):
        low, mid, high = (float(max(CENT, _quantise(lag * math.exp(q)))) for q in (ql, qm, qh))
        scored.append((commodity, actual, low, mid, high, lag))

    def metrics(items: list[tuple[str, float, float, float, float, float]]) -> SliceMetrics:
        n = len(items)
        return SliceMetrics(
            n=n,
            mape_mid=sum(abs(mid - a) / a for _, a, _, mid, _, _ in items) / n,
            coverage=sum(1 for _, a, lo, _, hi, _ in items if lo <= a <= hi) / n,
            baseline_mape=sum(abs(lag - a) / a for _, a, _, _, _, lag in items) / n,
        )

    overall = metrics(scored)
    by_commodity: dict[str, list] = defaultdict(list)
    for item in scored:
        by_commodity[item[0]].append(item)
    return EvaluationReport(
        cutoff=cut,
        n_train_rows=model.n_train_rows,
        n_test=overall.n,
        n_skipped=skipped,
        nominal_coverage=float(NOMINAL_COVERAGE),
        coverage=overall.coverage,
        mape_mid=overall.mape_mid,
        baseline_mape=overall.baseline_mape,
        mean_band_width_pct=sum((hi - lo) / mid for _, _, lo, mid, hi, _ in scored) / len(scored),
        by_commodity={c: metrics(items) for c, items in sorted(by_commodity.items())},
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_model(model: PriceModel, path: str | Path) -> Path:
    """Write the model with joblib and a JSON sidecar holding its sha256 and version."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, target)
    sidecar = {
        "model_version": model.model_version,
        "provenance": model.provenance,
        "sha256": _sha256(target),
        "trained_on": [d.isoformat() for d in model.trained_on],
        "n_train_rows": model.n_train_rows,
        "metadata": model.metadata,
    }
    target.with_suffix(".json").write_text(json.dumps(sidecar, indent=2, default=str), encoding="utf-8")
    return target


def load_model(path: str | Path) -> PriceModel:
    """Load a model written by save_model. The sha256 is checked *before* unpickling."""
    target = Path(path)
    sidecar = target.with_suffix(".json")
    if not target.is_file() or not sidecar.is_file():
        raise MarketDataError("price model artifact not found; run `python -m app.market.train`")
    try:
        expected = json.loads(sidecar.read_text(encoding="utf-8"))["sha256"]
    except (ValueError, KeyError, TypeError):
        raise MarketDataError("price model sidecar is malformed") from None
    if _sha256(target) != expected:
        raise MarketDataError("price model artifact failed its integrity check")
    model = joblib.load(target)
    if not isinstance(model, PriceModel):
        raise MarketDataError("price model artifact has the wrong type")
    return model
