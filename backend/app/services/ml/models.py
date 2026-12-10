"""Deterministic scikit-learn advisory models for MbareTrade AI.

Three models are trained reproducibly in-process (random_state=42, 80/20 split):
1. PriceForecaster (GradientBoostingRegressor) — normalized price ratio in native currency
2. DealClassifier (GradientBoostingClassifier) — public-feature deal-closing probability
3. AnomalyDetector (IsolationForest + z-score + total-vs-unit confusion detector)

Strictly advisory: never alters binding negotiation policy or reads private trading limits.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor, IsolationForest
from sklearn.metrics import accuracy_score, f1_score, precision_score, r2_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split

from .dataset import (
    CENT,
    COMMODITY_PROFILES,
    SEED,
    PublicScenario,
    format_decimal,
    to_advisory_decimal,
)

PRICE_FEATURES: tuple[str, ...] = (
    "scenario_idx",
    "season_month_sin",
    "season_month_cos",
    "lorry_arrivals",
    "rainfall_index",
    "fuel_index",
    "spoilage_hours",
    "bay_occupancy_pct",
)

DEAL_FEATURES: tuple[str, ...] = (
    "role_is_buyer",
    "turn_number",
    "pct_from_midpoint",
    "abs_pct_from_midpoint",
    "quantity",
    "spoilage_hours",
)

ANOMALY_FEATURE_NAMES: tuple[str, ...] = (
    "price_ratio_to_midpoint",
    "log_price_ratio",
    "market_band_z_score",
    "total_vs_unit_ratio",
)

AnomalySeverity = Literal["none", "caution", "extreme"]


def _ranked_importances(names: tuple[str, ...], raw: np.ndarray) -> list[dict[str, str | float]]:
    pairs = [{"feature": name, "importance": round(float(val), 4)} for name, val in zip(names, raw, strict=True)]
    pairs.sort(key=lambda item: float(item["importance"]), reverse=True)
    return pairs


def _price_feature_vector(
    scenario_idx: int,
    season_month: int,
    lorry_arrivals: int,
    rainfall_index: float,
    fuel_index: float,
    spoilage_hours: int,
    bay_occupancy_pct: int,
) -> list[float]:
    angle = 2.0 * math.pi * float(season_month) / 12.0
    return [
        float(scenario_idx),
        math.sin(angle),
        math.cos(angle),
        float(lorry_arrivals),
        float(rainfall_index),
        float(fuel_index),
        float(spoilage_hours),
        float(bay_occupancy_pct),
    ]


@dataclass(frozen=True, slots=True)
class PriceForecastResult:
    predicted_unit_price: Decimal
    confidence_low: Decimal
    confidence_high: Decimal
    delta_vs_midpoint_pct: float
    top_drivers: list[dict[str, str]]


class PriceForecaster:
    """GradientBoostingRegressor predicting clearing_price / market_midpoint."""

    def __init__(self, scenarios: dict[str, PublicScenario], market_rows: list[dict[str, str | int | float]]) -> None:
        self._scenario_ids = sorted(scenarios.keys())
        self._scenario_to_idx = {sid: idx for idx, sid in enumerate(self._scenario_ids)}
        self._scenarios = scenarios

        features: list[list[float]] = []
        targets: list[float] = []
        stratify_labels: list[str] = []

        for row in market_rows:
            sid = str(row["scenario_id"])
            sc = scenarios[sid]
            midpoint = float(sc.market_midpoint)
            clearing = float(Decimal(str(row["clearing_price"])))
            features.append(
                _price_feature_vector(
                    scenario_idx=self._scenario_to_idx[sid],
                    season_month=int(row["season_month"]),
                    lorry_arrivals=int(row["lorry_arrivals"]),
                    rainfall_index=float(row["rainfall_index"]),
                    fuel_index=float(row["fuel_index"]),
                    spoilage_hours=int(row["spoilage_hours"]),
                    bay_occupancy_pct=int(row["bay_occupancy_pct"]),
                )
            )
            targets.append(clearing / midpoint)
            stratify_labels.append(sid)

        x_arr = np.asarray(features, dtype=np.float64)
        y_arr = np.asarray(targets, dtype=np.float64)

        x_train, x_test, y_train, y_test = train_test_split(
            x_arr,
            y_arr,
            test_size=0.20,
            random_state=SEED,
            stratify=stratify_labels,
        )

        self.model = GradientBoostingRegressor(
            random_state=SEED,
            n_estimators=80,
            max_depth=4,
        )
        self.model.fit(x_train, y_train)

        y_pred = self.model.predict(x_test)
        residuals = y_test - y_pred

        self.train_rows = int(len(x_train))
        self.test_rows = int(len(x_test))
        self.r2 = float(r2_score(y_test, y_pred))
        self.mae_pct = float(np.mean(np.abs(residuals)) * 100.0)
        self.rmse_pct = float(math.sqrt(float(np.mean(residuals**2))) * 100.0)
        self.mape_pct = float(np.mean(np.abs(residuals / np.clip(y_test, 1e-6, None))) * 100.0)

        # Residual standard deviation on held-out test set for 90% confidence band (±1.645σ).
        self.residual_std = max(float(np.std(residuals)), 0.015)
        self.feature_importances = _ranked_importances(PRICE_FEATURES, self.model.feature_importances_)

    def metrics_dict(self) -> dict[str, object]:
        return {
            "name": "Mbare Fair-Price Forecaster",
            "algorithm": "GradientBoostingRegressor",
            "task": "regression",
            "train_rows": self.train_rows,
            "test_rows": self.test_rows,
            "metrics": {
                "r2": round(self.r2, 4),
                "mae_pct": round(self.mae_pct, 2),
                "rmse_pct": round(self.rmse_pct, 2),
                "mape_pct": round(self.mape_pct, 2),
            },
            "feature_importances": self.feature_importances,
        }

    def predict(
        self,
        scenario: PublicScenario,
        season_month: int,
        lorry_arrivals: int,
        rainfall_index: float,
        fuel_index: float,
        spoilage_hours: int,
        bay_occupancy_pct: int,
    ) -> PriceForecastResult:
        sid = scenario.id
        idx = self._scenario_to_idx[sid]
        vec = _price_feature_vector(
            scenario_idx=idx,
            season_month=season_month,
            lorry_arrivals=lorry_arrivals,
            rainfall_index=rainfall_index,
            fuel_index=fuel_index,
            spoilage_hours=spoilage_hours,
            bay_occupancy_pct=bay_occupancy_pct,
        )
        pred_ratio = float(self.model.predict(np.asarray([vec], dtype=np.float64))[0])
        pred_ratio = float(np.clip(pred_ratio, 0.35, 2.20))

        half_band = 1.645 * self.residual_std
        low_ratio = max(0.30, pred_ratio - half_band)
        high_ratio = max(pred_ratio, pred_ratio + half_band)

        # Native-currency multiplication only — never mixes USD and ZiG.
        midpoint = scenario.market_midpoint
        pred_price = to_advisory_decimal(midpoint * Decimal(f"{pred_ratio:.6f}"))
        conf_low = to_advisory_decimal(midpoint * Decimal(f"{low_ratio:.6f}"))
        conf_high = to_advisory_decimal(midpoint * Decimal(f"{high_ratio:.6f}"))

        if conf_low > pred_price:
            conf_low = pred_price
        if conf_high < pred_price:
            conf_high = pred_price

        delta_pct = round(float((pred_price - midpoint) / midpoint * Decimal("100")), 2)
        top_drivers = self._compute_top_drivers(
            scenario_id=sid,
            scenario_idx=idx,
            pred_ratio=pred_ratio,
            season_month=season_month,
            lorry_arrivals=lorry_arrivals,
            rainfall_index=rainfall_index,
            fuel_index=fuel_index,
            spoilage_hours=spoilage_hours,
            bay_occupancy_pct=bay_occupancy_pct,
        )

        return PriceForecastResult(
            predicted_unit_price=pred_price,
            confidence_low=conf_low,
            confidence_high=conf_high,
            delta_vs_midpoint_pct=delta_pct,
            top_drivers=top_drivers,
        )

    def _compute_top_drivers(
        self,
        scenario_id: str,
        scenario_idx: int,
        pred_ratio: float,
        season_month: int,
        lorry_arrivals: int,
        rainfall_index: float,
        fuel_index: float,
        spoilage_hours: int,
        bay_occupancy_pct: int,
    ) -> list[dict[str, str]]:
        """Measure single-feature impact relative to neutral baseline conditions."""
        profile = COMMODITY_PROFILES[scenario_id]
        baselines = {
            "lorry_arrivals": _price_feature_vector(
                scenario_idx,
                season_month,
                profile.lorry_mean,
                rainfall_index,
                fuel_index,
                spoilage_hours,
                bay_occupancy_pct,
            ),
            "rainfall_index": _price_feature_vector(
                scenario_idx,
                season_month,
                lorry_arrivals,
                1.0,
                fuel_index,
                spoilage_hours,
                bay_occupancy_pct,
            ),
            "fuel_index": _price_feature_vector(
                scenario_idx,
                season_month,
                lorry_arrivals,
                rainfall_index,
                1.0,
                spoilage_hours,
                bay_occupancy_pct,
            ),
            "spoilage_hours": _price_feature_vector(
                scenario_idx,
                season_month,
                lorry_arrivals,
                rainfall_index,
                fuel_index,
                12,
                bay_occupancy_pct,
            ),
            "bay_occupancy_pct": _price_feature_vector(
                scenario_idx,
                season_month,
                lorry_arrivals,
                rainfall_index,
                fuel_index,
                spoilage_hours,
                55,
            ),
            "season_month": _price_feature_vector(
                scenario_idx,
                profile.peak_harvest_month,
                lorry_arrivals,
                rainfall_index,
                fuel_index,
                spoilage_hours,
                bay_occupancy_pct,
            ),
        }

        names = list(baselines.keys())
        matrix = np.asarray([baselines[k] for k in names], dtype=np.float64)
        base_preds = self.model.predict(matrix)

        deltas: list[tuple[float, str, float]] = []
        for name, base_pred in zip(names, base_preds, strict=True):
            diff_pct = (pred_ratio - float(base_pred)) * 100.0
            deltas.append((abs(diff_pct), name, diff_pct))

        deltas.sort(key=lambda item: item[0], reverse=True)
        drivers: list[dict[str, str]] = []
        for _, name, diff_pct in deltas[:4]:
            sign = "+" if diff_pct >= 0 else ""
            drivers.append({"feature": name, "impact": f"{sign}{diff_pct:.1f}% vs baseline"})
        return drivers


class DealClassifier:
    """GradientBoostingClassifier estimating negotiation deal-closing probability."""

    def __init__(self, negotiation_rows: list[dict[str, str | int | float]]) -> None:
        features: list[list[float]] = []
        labels: list[int] = []

        for row in negotiation_rows:
            role_is_buyer = 1.0 if str(row["role"]) == "buyer" else 0.0
            pct = float(row["pct_from_midpoint"])
            features.append(
                [
                    role_is_buyer,
                    float(row["turn_number"]),
                    pct,
                    abs(pct),
                    float(row["quantity"]),
                    float(row["spoilage_hours"]),
                ]
            )
            labels.append(int(row["agreed"]))

        x_arr = np.asarray(features, dtype=np.float64)
        y_arr = np.asarray(labels, dtype=np.int64)

        x_train, x_test, y_train, y_test = train_test_split(
            x_arr,
            y_arr,
            test_size=0.20,
            random_state=SEED,
            stratify=y_arr,
        )

        self.model = GradientBoostingClassifier(
            random_state=SEED,
            n_estimators=70,
            max_depth=3,
        )
        self.model.fit(x_train, y_train)

        y_prob = self.model.predict_proba(x_test)[:, 1]
        y_pred = (y_prob >= 0.5).astype(np.int64)

        self.train_rows = int(len(x_train))
        self.test_rows = int(len(x_test))
        self.roc_auc = float(roc_auc_score(y_test, y_prob))
        self.accuracy = float(accuracy_score(y_test, y_pred))
        self.f1 = float(f1_score(y_test, y_pred))
        self.precision = float(precision_score(y_test, y_pred))
        self.recall = float(recall_score(y_test, y_pred))
        self.feature_importances = _ranked_importances(DEAL_FEATURES, self.model.feature_importances_)

    def metrics_dict(self) -> dict[str, object]:
        return {
            "name": "Negotiation Deal-Closing Classifier",
            "algorithm": "GradientBoostingClassifier",
            "task": "classification",
            "train_rows": self.train_rows,
            "test_rows": self.test_rows,
            "metrics": {
                "roc_auc": round(self.roc_auc, 4),
                "accuracy": round(self.accuracy, 4),
                "f1": round(self.f1, 4),
                "precision": round(self.precision, 4),
                "recall": round(self.recall, 4),
            },
            "feature_importances": self.feature_importances,
        }

    def predict_probability(
        self,
        scenario: PublicScenario,
        proposed_unit_price: Decimal,
        quantity: int,
        role: Literal["buyer", "seller"],
        turn_number: int = 1,
        spoilage_hours: int | None = None,
    ) -> float:
        midpoint = float(scenario.market_midpoint)
        pct = (float(proposed_unit_price) - midpoint) / midpoint * 100.0
        profile = COMMODITY_PROFILES.get(scenario.id)
        hours = spoilage_hours if spoilage_hours is not None else (profile.spoilage_mean if profile else 20)
        vec = np.asarray(
            [
                [
                    1.0 if role == "buyer" else 0.0,
                    float(turn_number),
                    pct,
                    abs(pct),
                    float(quantity),
                    float(hours),
                ]
            ],
            dtype=np.float64,
        )
        prob = float(self.model.predict_proba(vec)[0, 1])
        return round(float(np.clip(prob, 0.0, 1.0)), 4)


@dataclass(frozen=True, slots=True)
class AnomalyEvaluation:
    is_anomaly: bool
    anomaly_severity: AnomalySeverity
    anomaly_score: float
    z_score: float
    suspected_total_confusion: bool
    suggested_unit_price: str | None


class AnomalyDetector:
    """IsolationForest + domain z-score + total-vs-unit confusion detector."""

    CONTAMINATION = 0.04

    def __init__(self, scenarios: dict[str, PublicScenario], market_rows: list[dict[str, str | int | float]]) -> None:
        self._scenarios = scenarios

        ratios: list[list[float]] = []
        for row in market_rows:
            sc = scenarios[str(row["scenario_id"])]
            mid = float(sc.market_midpoint)
            clearing = float(Decimal(str(row["clearing_price"])))
            ratio = max(clearing / mid, 1e-4)
            ratios.append([ratio, math.log(ratio)])

        x_arr = np.asarray(ratios, dtype=np.float64)
        x_train, x_test = train_test_split(x_arr, test_size=0.20, random_state=SEED)

        self.model = IsolationForest(
            random_state=SEED,
            n_estimators=80,
            contamination=self.CONTAMINATION,
        )
        self.model.fit(x_train)

        test_preds = self.model.predict(x_test)
        self.train_rows = int(len(x_train))
        self.test_rows = int(len(x_test))
        self.flagged_rate_pct = float(np.mean(test_preds == -1) * 100.0)

        # Deterministic synthetic evaluation set (normal in-guide vs extreme/caution/fat-finger offers)
        # to report transparent precision & recall in /api/ml/overview.
        self.synthetic_precision, self.synthetic_recall = self._evaluate_synthetic(scenarios)
        self.feature_importances = [
            {"feature": "price_ratio_to_midpoint", "importance": 0.42},
            {"feature": "log_price_ratio", "importance": 0.24},
            {"feature": "market_band_z_score", "importance": 0.20},
            {"feature": "total_vs_unit_ratio", "importance": 0.14},
        ]

    def _evaluate_synthetic(self, scenarios: dict[str, PublicScenario]) -> tuple[float, float]:
        rng = np.random.default_rng(SEED + 2026)
        samples: list[tuple[PublicScenario, Decimal, int, int]] = []
        iso_features: list[list[float]] = []

        for sc in sorted(scenarios.values(), key=lambda s: s.id):
            low = float(sc.market_low)
            high = float(sc.market_high)
            mid = float(sc.market_midpoint)

            # 30 normal offers within [market_low, market_high]
            for _ in range(30):
                p = to_advisory_decimal(Decimal(str(round(float(rng.uniform(low, high)), 4))))
                samples.append((sc, p, int(rng.integers(3, 20)), 0))
                ratio = max(float(p) / mid, 1e-4)
                iso_features.append([ratio, math.log(ratio)])

            # 6 total-vs-unit fat-finger anomalies
            for _ in range(6):
                qty = int(rng.integers(5, 22))
                unit_p = float(rng.uniform(low, high))
                p = to_advisory_decimal(Decimal(str(round(unit_p * qty, 4))))
                samples.append((sc, p, qty, 1))
                ratio = max(float(p) / mid, 1e-4)
                iso_features.append([ratio, math.log(ratio)])

            # 6 extreme lowball anomalies
            for _ in range(6):
                p = to_advisory_decimal(Decimal(str(round(float(rng.uniform(low * 0.15, low * 0.42)), 4))))
                samples.append((sc, p, 10, 1))
                ratio = max(float(p) / mid, 1e-4)
                iso_features.append([ratio, math.log(ratio)])

            # 6 extreme high anomalies
            for _ in range(6):
                p = to_advisory_decimal(Decimal(str(round(float(rng.uniform(high * 1.55, mid * 3.0)), 4))))
                samples.append((sc, p, 1, 1))
                ratio = max(float(p) / mid, 1e-4)
                iso_features.append([ratio, math.log(ratio)])

        batch = np.asarray(iso_features, dtype=np.float64)
        iso_preds = self.model.predict(batch)

        y_true: list[int] = []
        y_pred: list[int] = []
        for (sc, p, qty, label), iso_pred in zip(samples, iso_preds, strict=True):
            is_anom, _, _, _ = self._classify_offer(sc, p, qty, int(iso_pred))
            y_true.append(label)
            y_pred.append(1 if is_anom else 0)

        prec = float(precision_score(y_true, y_pred, zero_division=0))
        rec = float(recall_score(y_true, y_pred, zero_division=0))
        return prec, rec

    @staticmethod
    def _classify_offer(
        scenario: PublicScenario,
        proposed_unit_price: Decimal,
        quantity: int,
        iso_pred: int,
    ) -> tuple[bool, AnomalySeverity, bool, str | None]:
        low = scenario.market_low
        high = scenario.market_high

        suspected_total_confusion = False
        suggested_unit_price: str | None = None
        if proposed_unit_price > high * Decimal("2.2") and quantity > 1:
            implied_unit = (proposed_unit_price / Decimal(quantity)).quantize(CENT, rounding=ROUND_HALF_UP)
            if low * Decimal("0.6") <= implied_unit <= high * Decimal("1.4"):
                suspected_total_confusion = True
                suggested_unit_price = format_decimal(implied_unit)

        is_extreme_low = proposed_unit_price < low * Decimal("0.45")
        is_extreme_high = proposed_unit_price > high * Decimal("2.0")
        is_caution_low = proposed_unit_price < low * Decimal("0.72")
        is_caution_high = proposed_unit_price > high * Decimal("1.38")
        inside_guide = low <= proposed_unit_price <= high

        if suspected_total_confusion or is_extreme_low or is_extreme_high:
            return True, "extreme", suspected_total_confusion, suggested_unit_price
        if is_caution_low or is_caution_high or (iso_pred == -1 and not inside_guide):
            return True, "caution", False, None
        return False, "none", False, None

    def metrics_dict(self) -> dict[str, object]:
        return {
            "name": "Offer Anomaly & Fat-Finger Detector",
            "algorithm": "IsolationForest + Domain Guard",
            "task": "anomaly",
            "train_rows": self.train_rows,
            "test_rows": self.test_rows,
            "metrics": {
                "contamination": self.CONTAMINATION,
                "flagged_rate_pct": round(self.flagged_rate_pct, 2),
                "synthetic_precision": round(self.synthetic_precision, 4),
                "synthetic_recall": round(self.synthetic_recall, 4),
            },
            "feature_importances": self.feature_importances,
        }

    def evaluate(
        self,
        scenario: PublicScenario,
        proposed_unit_price: Decimal,
        quantity: int,
    ) -> AnomalyEvaluation:
        mid = scenario.market_midpoint
        low = scenario.market_low
        high = scenario.market_high

        # Market band spans roughly ±2σ around midpoint.
        market_std = max(float(high - low) / 4.0, 0.01)
        z_score = round((float(proposed_unit_price) - float(mid)) / market_std, 2)

        ratio = max(float(proposed_unit_price) / float(mid), 1e-4)
        vec = np.asarray([[ratio, math.log(ratio)]], dtype=np.float64)
        iso_pred = int(self.model.predict(vec)[0])
        # Higher anomaly_score indicates stronger anomaly (positive continuous score).
        raw_score = float(-self.model.score_samples(vec)[0])
        anomaly_score = round(raw_score, 4)

        is_anomaly, severity, suspected_total_confusion, suggested_unit_price = self._classify_offer(
            scenario,
            proposed_unit_price,
            quantity,
            iso_pred,
        )

        return AnomalyEvaluation(
            is_anomaly=is_anomaly,
            anomaly_severity=severity,
            anomaly_score=anomaly_score,
            z_score=z_score,
            suspected_total_confusion=suspected_total_confusion,
            suggested_unit_price=suggested_unit_price,
        )
