"""Unit tests for the advisory ML pipeline, datasets, models, and secret boundary (ADR-0008)."""

from __future__ import annotations

import math
import re
from decimal import Decimal
from pathlib import Path

import pytest

from app.api.schemas import (
    MLDatasetSampleResponse,
    MLForecastResponse,
    MLOfferCheckResponse,
    MLOverviewResponse,
)
from app.services.ml import (
    MARKET_CSV_PATH,
    MARKET_DATASET_SCHEMA,
    NEGOTIATIONS_CSV_PATH,
    MLIntelligenceService,
    get_ml_service,
    load_market_rows,
    load_negotiation_rows,
)

TWO_DP_RE = re.compile(r"^\d+\.\d{2}$")
ML_PACKAGE_DIR = Path(__file__).resolve().parents[3] / "app" / "services" / "ml"
EXPECTED_SCENARIOS = {f"MB{i:02d}" for i in range(1, 11)}


@pytest.fixture(scope="module")
def ml_service() -> MLIntelligenceService:
    return get_ml_service()


def test_csv_datasets_exist_and_are_valid() -> None:
    assert MARKET_CSV_PATH.exists(), f"Missing market CSV: {MARKET_CSV_PATH}"
    assert NEGOTIATIONS_CSV_PATH.exists(), f"Missing negotiations CSV: {NEGOTIATIONS_CSV_PATH}"

    market_rows = load_market_rows()
    neg_rows = load_negotiation_rows()

    assert len(market_rows) == 3_000
    assert len(neg_rows) == 1_500

    schema_names = [col["name"] for col in MARKET_DATASET_SCHEMA]
    assert len(schema_names) == 18
    assert list(market_rows[0].keys()) == schema_names

    market_scenarios = {str(r["scenario_id"]) for r in market_rows}
    neg_scenarios = {str(r["scenario_id"]) for r in neg_rows}
    assert market_scenarios == EXPECTED_SCENARIOS
    assert neg_scenarios == EXPECTED_SCENARIOS

    for row in market_rows:
        for money_col in ("market_low", "market_high", "clearing_price"):
            val = str(row[money_col])
            assert TWO_DP_RE.match(val), f"Invalid 2-dp money value {val!r} in {money_col}"
            dec = Decimal(val)
            assert dec > 0 and dec.is_finite()
        assert not math.isnan(float(row["rainfall_index"]))
        assert not math.isnan(float(row["fuel_index"]))
        assert row["currency"] in ("USD", "ZiG")
        assert row["spoilage_risk"] in ("low", "medium", "high")
        assert row["bay_stress"] in ("calm", "busy", "congested")

    for row in neg_rows:
        for money_col in ("proposed_price", "market_midpoint", "market_spread"):
            val = str(row[money_col])
            assert TWO_DP_RE.match(val), f"Invalid 2-dp money value {val!r} in {money_col}"
            assert Decimal(val) > 0
        assert row["role"] in ("buyer", "seller")
        assert row["agreed"] in (0, 1)
        assert not math.isnan(float(row["pct_from_midpoint"]))


def test_model_quality_thresholds_and_determinism(ml_service: MLIntelligenceService) -> None:
    ov = ml_service.overview(language="en")
    validated = MLOverviewResponse.model_validate(ov)

    pf_metrics = validated.models.price_forecaster.metrics
    dc_metrics = validated.models.deal_classifier.metrics
    ad_metrics = validated.models.anomaly_detector.metrics

    assert pf_metrics["r2"] >= 0.65, f"Expected R2 >= 0.65, got {pf_metrics['r2']}"
    assert dc_metrics["roc_auc"] >= 0.80, f"Expected ROC-AUC >= 0.80, got {dc_metrics['roc_auc']}"
    assert dc_metrics["accuracy"] >= 0.75, f"Expected Accuracy >= 0.75, got {dc_metrics['accuracy']}"
    assert ad_metrics["contamination"] == 0.04
    assert ad_metrics["synthetic_precision"] >= 0.90
    assert ad_metrics["synthetic_recall"] >= 0.90

    # Deterministic repeatability across fresh instances.
    fresh = MLIntelligenceService()
    fresh_ov = fresh.overview(language="en")
    assert fresh_ov["models"] == ov["models"]
    assert fresh_ov["smart_city_pulse"] == ov["smart_city_pulse"]


@pytest.mark.parametrize("language", ["en", "sn", "nd"])
def test_overview_localized_and_schema_valid(ml_service: MLIntelligenceService, language: str) -> None:
    ov = ml_service.overview(language=language)  # type: ignore[arg-type]
    parsed = MLOverviewResponse.model_validate(ov)

    assert parsed.dataset.market_rows == 3_000
    assert parsed.dataset.negotiation_rows == 1_500
    assert parsed.dataset.commodities == 10
    assert parsed.dataset.seed == 42
    assert len(parsed.smart_city_pulse) == 10
    assert {bay.scenario_id for bay in parsed.smart_city_pulse} == EXPECTED_SCENARIOS
    assert len(parsed.nds2_kpis) == 4
    assert parsed.advisory_disclaimer.strip() != ""


@pytest.mark.parametrize(
    ("scenario_id", "expected_currency"),
    [
        ("MB01", "USD"),
        ("MB02", "ZiG"),
    ],
)
@pytest.mark.parametrize("language", ["en", "sn", "nd"])
def test_forecast_usd_and_zig_trilingual(
    ml_service: MLIntelligenceService,
    scenario_id: str,
    expected_currency: str,
    language: str,
) -> None:
    res = ml_service.forecast(
        scenario_id=scenario_id,
        season_month=7,
        lorry_arrivals=30,
        rainfall_index=1.0,
        fuel_index=1.05,
        spoilage_hours=18,
        bay_occupancy_pct=60,
        language=language,  # type: ignore[arg-type]
    )
    parsed = MLForecastResponse.model_validate(res)

    assert parsed.scenario_id == scenario_id
    assert parsed.currency == expected_currency
    for field in (
        parsed.predicted_unit_price,
        parsed.confidence_low,
        parsed.confidence_high,
        parsed.market_guide_low,
        parsed.market_guide_high,
    ):
        assert TWO_DP_RE.match(field), f"Expected exact 2-dp string, got {field!r}"

    low = Decimal(parsed.confidence_low)
    pred = Decimal(parsed.predicted_unit_price)
    high = Decimal(parsed.confidence_high)
    assert low <= pred <= high
    assert parsed.currency in parsed.advisory_summary
    assert parsed.predicted_unit_price in parsed.advisory_summary
    assert len(parsed.top_drivers) >= 1


def test_forecast_supply_shock_directionality(ml_service: MLIntelligenceService) -> None:
    scarcity = ml_service.forecast(
        scenario_id="MB01",
        season_month=1,
        lorry_arrivals=8,
        rainfall_index=1.0,
        fuel_index=1.0,
        spoilage_hours=12,
        bay_occupancy_pct=55,
    )
    abundant = ml_service.forecast(
        scenario_id="MB01",
        season_month=1,
        lorry_arrivals=80,
        rainfall_index=1.0,
        fuel_index=1.0,
        spoilage_hours=12,
        bay_occupancy_pct=55,
    )
    assert Decimal(str(abundant["predicted_unit_price"])) < Decimal(str(scarcity["predicted_unit_price"]))


def test_check_offer_normal_market_offer(ml_service: MLIntelligenceService) -> None:
    res = ml_service.check_offer(
        scenario_id="MB01",
        proposed_unit_price=Decimal("9.00"),
        quantity=10,
        role="buyer",
        turn_number=2,
        language="en",
    )
    parsed = MLOfferCheckResponse.model_validate(res)

    assert parsed.scenario_id == "MB01"
    assert parsed.currency == "USD"
    assert parsed.is_anomaly is False
    assert parsed.anomaly_severity == "none"
    assert parsed.suspected_total_confusion is False
    assert parsed.suggested_unit_price is None
    assert parsed.deal_probability >= 0.60
    assert parsed.posture in ("strong", "balanced")


def test_check_offer_fat_finger_total_vs_unit_trilingual(ml_service: MLIntelligenceService) -> None:
    messages: dict[str, str] = {}
    for lang in ("en", "sn", "nd"):
        res = ml_service.check_offer(
            scenario_id="MB06",
            proposed_unit_price=Decimal("150.00"),
            quantity=17,
            role="buyer",
            turn_number=1,
            language=lang,  # type: ignore[arg-type]
        )
        parsed = MLOfferCheckResponse.model_validate(res)

        assert parsed.scenario_id == "MB06"
        assert parsed.currency == "USD"
        assert parsed.is_anomaly is True
        assert parsed.anomaly_severity == "extreme"
        assert parsed.suspected_total_confusion is True
        assert parsed.suggested_unit_price == "8.82"
        assert parsed.posture == "risky"
        assert "8.82" in parsed.advisory_message
        messages[lang] = parsed.advisory_message

    assert len(set(messages.values())) == 3, "Expected distinct trilingual advisory messages"


def test_check_offer_extreme_lowball_flagged(ml_service: MLIntelligenceService) -> None:
    res = ml_service.check_offer(
        scenario_id="MB01",
        proposed_unit_price=Decimal("2.00"),
        quantity=10,
        role="buyer",
        turn_number=1,
        language="en",
    )
    parsed = MLOfferCheckResponse.model_validate(res)

    assert parsed.is_anomaly is True
    assert parsed.anomaly_severity == "extreme"
    assert parsed.suspected_total_confusion is False
    assert parsed.suggested_unit_price is None
    assert parsed.posture == "risky"


def test_unknown_scenario_raises_key_error(ml_service: MLIntelligenceService) -> None:
    with pytest.raises(KeyError):
        ml_service.forecast("P99", 6, 30, 1.0, 1.0, 12, 50)
    with pytest.raises(KeyError):
        ml_service.check_offer("P99", Decimal("10.00"), 5, "buyer")
    with pytest.raises(KeyError):
        ml_service.dataset_sample(limit=10, scenario_id="P99")


def test_dataset_sample_pagination_and_filter(ml_service: MLIntelligenceService) -> None:
    all_sample = MLDatasetSampleResponse.model_validate(ml_service.dataset_sample(limit=15))
    assert all_sample.total_rows == 3_000
    assert all_sample.returned_rows == 15
    assert len(all_sample.rows) == 15
    assert len(all_sample.columns) == 18

    p02_sample = MLDatasetSampleResponse.model_validate(ml_service.dataset_sample(limit=20, scenario_id="MB02"))
    assert p02_sample.total_rows == 300
    assert p02_sample.returned_rows == 20
    assert all(row["scenario_id"] == "MB02" and row["currency"] == "ZiG" for row in p02_sample.rows)


def test_secret_boundary_invariant() -> None:
    py_files = sorted(ML_PACKAGE_DIR.rglob("*.py"))
    assert len(py_files) >= 4
    forbidden_tokens = ("ReservationPrice", "reveal_to_policy")
    for file_path in py_files:
        content = file_path.read_text(encoding="utf-8")
        for token in forbidden_tokens:
            assert token not in content, f"Forbidden secret symbol {token!r} found in {file_path}"
