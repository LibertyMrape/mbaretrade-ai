"""Advisory ML intelligence service for Smart Agriculture & Smart City telemetry.

Operates exclusively on public market data and public scenario fields. Never accesses
private trading limits or modifies binding negotiation state. All monetary strings are
exact 2-dp Decimal strings in each commodity's native currency (USD or ZiG).
"""

from __future__ import annotations

import threading
from decimal import Decimal
from pathlib import Path
from typing import Literal

from .dataset import (
    ALL_DISTRICTS,
    COMMODITY_PROFILES,
    MARKET_DATASET_SCHEMA,
    SEED,
    PublicScenario,
    classify_bay_stress,
    classify_spoilage_risk,
    format_decimal,
    load_market_rows,
    load_negotiation_rows,
    load_public_scenarios,
    to_advisory_decimal,
)
from .models import AnomalyDetector, DealClassifier, PriceForecaster

Language = Literal["en", "sn", "nd"]
RoleSide = Literal["buyer", "seller"]
Posture = Literal["strong", "balanced", "risky"]

_CURRENT_BAY_SNAPSHOT: dict[str, dict[str, int | float | str]] = {
    "MB01": {
        "district_origin": "Mutoko",
        "season_month": 12,
        "lorry_arrivals": 31,
        "rainfall_index": 1.18,
        "fuel_index": 1.10,
        "spoilage_hours": 22,
        "bay_occupancy_pct": 68,
    },
    "MB02": {
        "district_origin": "Domboshava",
        "season_month": 12,
        "lorry_arrivals": 46,
        "rainfall_index": 1.24,
        "fuel_index": 1.12,
        "spoilage_hours": 26,
        "bay_occupancy_pct": 86,
    },
    "MB03": {
        "district_origin": "Mazowe",
        "season_month": 12,
        "lorry_arrivals": 24,
        "rainfall_index": 1.12,
        "fuel_index": 1.08,
        "spoilage_hours": 34,
        "bay_occupancy_pct": 49,
    },
    "MB04": {
        "district_origin": "Marondera",
        "season_month": 12,
        "lorry_arrivals": 19,
        "rainfall_index": 1.05,
        "fuel_index": 1.11,
        "spoilage_hours": 28,
        "bay_occupancy_pct": 44,
    },
    "MB05": {
        "district_origin": "Harare Wholesale",
        "season_month": 12,
        "lorry_arrivals": 33,
        "rainfall_index": 1.00,
        "fuel_index": 1.14,
        "spoilage_hours": 18,
        "bay_occupancy_pct": 63,
    },
    "MB06": {
        "district_origin": "Goromonzi",
        "season_month": 12,
        "lorry_arrivals": 39,
        "rainfall_index": 1.20,
        "fuel_index": 1.09,
        "spoilage_hours": 30,
        "bay_occupancy_pct": 82,
    },
    "MB07": {
        "district_origin": "Domboshava",
        "season_month": 12,
        "lorry_arrivals": 44,
        "rainfall_index": 1.22,
        "fuel_index": 1.1,
        "spoilage_hours": 14,
        "bay_occupancy_pct": 80,
    },
    "MB08": {
        "district_origin": "Marondera",
        "season_month": 12,
        "lorry_arrivals": 27,
        "rainfall_index": 1.15,
        "fuel_index": 1.13,
        "spoilage_hours": 30,
        "bay_occupancy_pct": 57,
    },
    "MB09": {
        "district_origin": "Mutoko",
        "season_month": 12,
        "lorry_arrivals": 16,
        "rainfall_index": 1.08,
        "fuel_index": 1.12,
        "spoilage_hours": 40,
        "bay_occupancy_pct": 45,
    },
    "MB10": {
        "district_origin": "Mutoko",
        "season_month": 12,
        "lorry_arrivals": 25,
        "rainfall_index": 1.19,
        "fuel_index": 1.09,
        "spoilage_hours": 26,
        "bay_occupancy_pct": 61,
    },
}

_ADVISORY_DISCLAIMERS: dict[Language, str] = {
    "en": (
        "Strictly advisory ML telemetry trained only on a synthetic (generated) Mbare Musika demo dataset, "
        "not recorded prices. "
        "It never reads private trading limits, never converts USD/ZiG, and never binds deals."
    ),
    "sn": (
        "Uyu mazano eML akavakirwa chete pane data yekuedza yakagadzirwa (synthetic) yeMbare Musika, "
        "kwete mitengo chaiyo. "
        "Haaverengi miganhu yakavanzika, haachinji USD/ZiG, uye haasungi zvibvumirano."
    ),
    "nd": (
        "Lokhu ngumhlahlandlela we-ML oqeqeshwe kuphela kudatha yokuhlola eyenziweyo (synthetic) yeMbare Musika, "
        "hatshi intengo zangempela. "
        "Akufundi imikhawulo eyimfihlo, akuguquli i-USD/ZiG, njalo akubophi izivumelwano."
    ),
}

_SPOILAGE_LABELS: dict[Language, dict[str, str]] = {
    "en": {"low": "low", "medium": "moderate", "high": "high"},
    "sn": {"low": "shoma", "medium": "pakati nepakati", "high": "yakakwira"},
    "nd": {"low": "encane", "medium": "ephakathi", "high": "ephezulu"},
}

_BAY_STRESS_LABELS: dict[Language, dict[str, str]] = {
    "en": {"calm": "calm", "busy": "busy", "congested": "congested"},
    "sn": {"calm": "yakadzikama", "busy": "yakabatikana", "congested": "yakazara zvakanyanya"},
    "nd": {"calm": "ezolileyo", "busy": "ematasatasa", "congested": "egcwele kakhulu"},
}


def _normalize_language(language: str) -> Language:
    if language in ("en", "sn", "nd"):
        return language  # type: ignore[return-value]
    return "en"


def _nds2_kpis(language: Language, forecaster_r2: float, classifier_auc: float) -> list[dict[str, str]]:
    r2_pct = f"{round(forecaster_r2 * 100, 1)}%"
    auc_str = f"{classifier_auc:.2f}"
    if language == "sn":
        return [
            {
                "code": "NDS2-AGRI-01",
                "pillar": "Kuchengetedzwa kweZvikafu",
                "label": "Kuderedza Kuwora kweZvirimwa",
                "value": f"R² {r2_pct}",
                "detail": "Kufanotaura mutengo weMbare Musika kunobatsira varimi kutengesa zvirimwa zvisati zvaora.",
            },
            {
                "code": "NDS2-DIGI-02",
                "pillar": "Upfumi hweDhijitari",
                "label": "Kubatanidzwa kweMitauro Mitatu",
                "value": "EN / SN / ND + Izwi",
                "detail": "Mazano eML nemutengo unowanikwa muchiRungu, chiShona, neisiNdebele kune vose.",
            },
            {
                "code": "NDS2-FIN-03",
                "pillar": "Kugadzikana kweMari",
                "label": "Kuchengetedzwa kweUSD neZiG",
                "value": "0% Kusanganiswa",
                "detail": "Mitengo yeUSD neZiG inochengetwa yakaparadzana zvizere nechokwadi cheDecimal 2-dp.",
            },
            {
                "code": "NDS2-CITY-04",
                "pillar": "Maguta Akangwara",
                "label": "Kutariswa kweMabheyi eMbare",
                "value": f"ROC-AUC {auc_str}",
                "detail": "Kuwona rori dzinotakura zvirimwa, kuzara kwemabheyi, nekudzivirira zvikanganiso zvemutengo.",
            },
        ]
    if language == "nd":
        return [
            {
                "code": "NDS2-AGRI-01",
                "pillar": "Ukuvikeleka Kokudla",
                "label": "Ukwehlisa Ukubola Kwezilimo",
                "value": f"R² {r2_pct}",
                "detail": "Ukubikezela intengo yeMbare Musika kusiza abalimi bathengise izilimo zingakaboli.",
            },
            {
                "code": "NDS2-DIGI-02",
                "pillar": "Umnotho Wedijithali",
                "label": "Ukufakwa Kwezilimi Ezintathu",
                "value": "EN / SN / ND + Ilizwi",
                "detail": "Umhlahlandlela we-ML uyatholakala ngesiNgisi, isiShona, lesiNdebele kubathengisi bonke.",
            },
            {
                "code": "NDS2-FIN-03",
                "pillar": "Ukuzinza Kwemali",
                "label": "Ubuqotho be-USD le-ZiG",
                "value": "0% Ukuxutshwa",
                "detail": "Intengo ye-USD le-ZiG igcinwa yehlukanisiwe ngokupheleleyo nge-Decimal 2-dp.",
            },
            {
                "code": "NDS2-CITY-04",
                "pillar": "Amadolobha Ahlakaniphile",
                "label": "Ukulandelela Amabheyi eMbare",
                "value": f"ROC-AUC {auc_str}",
                "detail": "Ukubona amalori ezilimo, ukugcwala kwamabheyi, lokuvikela amaphutha entengo.",
            },
        ]
    return [
        {
            "code": "NDS2-AGRI-01",
            "pillar": "Food Security & Smart Agriculture",
            "label": "Post-Harvest Spoilage Mitigation",
            "value": f"R² {r2_pct}",
            "detail": "Fair-price forecasting helps Mutoko and Domboshava growers clear perishables before spoilage.",
        },
        {
            "code": "NDS2-DIGI-02",
            "pillar": "Digital Economy & Inclusion",
            "label": "Trilingual & Voice Accessibility",
            "value": "EN / SN / ND + Voice",
            "detail": "Advisory market intelligence delivered in English, chiShona, and isiNdebele for every trader.",
        },
        {
            "code": "NDS2-FIN-03",
            "pillar": "Macroeconomic Stability",
            "label": "Dual-Currency USD / ZiG Integrity",
            "value": "0% Cross-Mix",
            "detail": "USD and ZiG wholesale markets stay strictly separated with exact 2-dp Decimal precision.",
        },
        {
            "code": "NDS2-CITY-04",
            "pillar": "Smart Cities & Urban Markets",
            "label": "Mbare Musika Market Formalisation",
            "value": f"ROC-AUC {auc_str}",
            "detail": "Live bay congestion telemetry and fat-finger offer guards bring transparency to Harare bays.",
        },
    ]


def _forecast_summary(
    language: Language,
    scenario: PublicScenario,
    predicted_str: str,
    low_str: str,
    high_str: str,
    spoilage_risk: str,
    bay_stress: str,
) -> str:
    spoil_txt = _SPOILAGE_LABELS[language][spoilage_risk]
    bay_txt = _BAY_STRESS_LABELS[language][bay_stress]
    ccy = scenario.currency
    if language == "sn":
        return (
            f"Mutengo wakafanotaurwa we{scenario.item} ndi{ccy} {predicted_str} pa{scenario.unit} "
            f"(chikamu che90%: {ccy} {low_str}–{high_str}). "
            f"Njodzi yekuwora: {spoil_txt}; mamiriro ebheyi reMbare: {bay_txt}. Mazano chete."
        )
    if language == "nd":
        return (
            f"Intengo ebikezelweyo ye-{scenario.item} yi-{ccy} {predicted_str} nge-{scenario.unit} "
            f"(uhla lwe-90%: {ccy} {low_str}–{high_str}). "
            f"Ingozi yokubola: {spoil_txt}; isimo sebheyi yeMbare: {bay_txt}. Ngumhlahlandlela kuphela."
        )
    return (
        f"Estimated fair clearing price for {scenario.item} is {ccy} {predicted_str} per {scenario.unit} "
        f"(90% band: {ccy} {low_str}–{high_str}). "
        f"Spoilage risk is {spoil_txt} and Mbare bay stress is {bay_txt}. Advisory only."
    )


def _offer_advisory_message(
    language: Language,
    scenario: PublicScenario,
    proposed_str: str,
    quantity: int,
    anomaly_severity: str,
    suspected_total_confusion: bool,
    suggested_unit_price: str | None,
    deal_probability: float,
) -> str:
    ccy = scenario.currency
    low_str = format_decimal(scenario.market_low)
    high_str = format_decimal(scenario.market_high)
    prob_pct = round(deal_probability * 100)

    if suspected_total_confusion and suggested_unit_price is not None:
        if language == "sn":
            return (
                f"Chenjerera: {ccy} {proposed_str} inoratidzika semutengo wakazara wezvikamu {quantity}, "
                f"kwete mutengo we{scenario.unit} imwe chete. Tarisa kana waireva {ccy} {suggested_unit_price} "
                f"pa{scenario.unit} (musika weMbare: {ccy} {low_str}–{high_str})."
            )
        if language == "nd":
            return (
                f"Qaphela: i-{ccy} {proposed_str} ikhanya njengentengo epheleleyo yezingxenye ezingu-{quantity}, "
                f"hatshi intengo ye-{scenario.unit} eyodwa. Hlola ukuthi ubungatsho i-{ccy} {suggested_unit_price} "
                f"nge-{scenario.unit} (imakethe yeMbare: {ccy} {low_str}–{high_str})."
            )
        return (
            f"Warning: {ccy} {proposed_str} looks like a total for {quantity} units rather than a per-unit price. "
            f"Did you mean {ccy} {suggested_unit_price} per {scenario.unit}? "
            f"(Mbare Musika guide: {ccy} {low_str}–{high_str})."
        )

    if anomaly_severity == "extreme":
        if language == "sn":
            return (
                f"Yambiro yakasimba: {ccy} {proposed_str} pa{scenario.unit} iri kure zvakanyanya nemutengo "
                f"weMbare Musika ({ccy} {low_str}–{high_str}). Mukana wekubvumirana wakaderera (~{prob_pct}%)."
            )
        if language == "nd":
            return (
                f"Isixwayiso esikhulu: i-{ccy} {proposed_str} nge-{scenario.unit} ikhatshana kakhulu lentengo "
                f"yeMbare Musika ({ccy} {low_str}–{high_str}). Amathuba okuvumelana aphansi (~{prob_pct}%)."
            )
        return (
            f"Extreme outlier alert: {ccy} {proposed_str} per {scenario.unit} is far outside the Mbare Musika guide "
            f"({ccy} {low_str}–{high_str}). Estimated deal likelihood is low (~{prob_pct}%)."
        )

    if anomaly_severity == "caution":
        if language == "sn":
            return (
                f"Chenjedzo: {ccy} {proposed_str} pa{scenario.unit} iri kunze kwemutengo wemusika weMbare "
                f"({ccy} {low_str}–{high_str}). Mukana wekubvumirana unofungidzirwa kuve ~{prob_pct}%."
            )
        if language == "nd":
            return (
                f"Isixwayiso: i-{ccy} {proposed_str} nge-{scenario.unit} ingaphandle kohla lwemakethe yeMbare "
                f"({ccy} {low_str}–{high_str}). Amathuba okuvumelana alinganiselwa ku-~{prob_pct}%."
            )
        return (
            f"Caution: {ccy} {proposed_str} per {scenario.unit} sits outside the typical Mbare Musika guide "
            f"({ccy} {low_str}–{high_str}). Estimated deal probability is ~{prob_pct}%."
        )

    if language == "sn":
        return (
            f"Mutengo we{ccy} {proposed_str} pa{scenario.unit} uri mukati memutengo wemusika weMbare "
            f"({ccy} {low_str}–{high_str}). Mukana unofungidzirwa wekubvumirana: ~{prob_pct}%."
        )
    if language == "nd":
        return (
            f"Intengo ye-{ccy} {proposed_str} nge-{scenario.unit} isohleni lwemakethe yeMbare "
            f"({ccy} {low_str}–{high_str}). Amathuba okuvumelana alinganiselwayo: ~{prob_pct}%."
        )
    return (
        f"{ccy} {proposed_str} per {scenario.unit} is well aligned with the Mbare Musika guide "
        f"({ccy} {low_str}–{high_str}). Estimated deal probability: ~{prob_pct}%."
    )


class MLIntelligenceService:
    """Thread-safe in-process ML advisory service backed by deterministic scikit-learn models."""

    def __init__(
        self,
        briefs_path: Path | None = None,
        market_csv_path: Path | None = None,
        negotiations_csv_path: Path | None = None,
    ) -> None:
        self.scenarios: dict[str, PublicScenario] = load_public_scenarios(briefs_path)
        self.market_rows = load_market_rows(market_csv_path)
        self.negotiation_rows = load_negotiation_rows(negotiations_csv_path)

        self.price_forecaster = PriceForecaster(self.scenarios, self.market_rows)
        self.deal_classifier = DealClassifier(self.negotiation_rows)
        self.anomaly_detector = AnomalyDetector(self.scenarios, self.market_rows)

        self._smart_city_pulse = self._build_smart_city_pulse()

    def _build_smart_city_pulse(self) -> list[dict[str, str | int]]:
        pulse: list[dict[str, str | int]] = []
        for sid in sorted(self.scenarios.keys()):
            sc = self.scenarios[sid]
            snap = _CURRENT_BAY_SNAPSHOT.get(sid)
            profile = COMMODITY_PROFILES[sid]
            district = str(snap["district_origin"]) if snap else profile.districts[0]
            month = int(snap["season_month"]) if snap else 12
            lorries = int(snap["lorry_arrivals"]) if snap else profile.lorry_mean
            rain = float(snap["rainfall_index"]) if snap else 1.0
            fuel = float(snap["fuel_index"]) if snap else 1.08
            spoilage = int(snap["spoilage_hours"]) if snap else profile.spoilage_mean
            bay_occ = int(snap["bay_occupancy_pct"]) if snap else profile.bay_occupancy_mean

            pred = self.price_forecaster.predict(
                scenario=sc,
                season_month=month,
                lorry_arrivals=lorries,
                rainfall_index=rain,
                fuel_index=fuel,
                spoilage_hours=spoilage,
                bay_occupancy_pct=bay_occ,
            )
            pulse.append(
                {
                    "scenario_id": sid,
                    "item": sc.item,
                    "unit": sc.unit,
                    "currency": sc.currency,
                    "district_origin": district,
                    "market_low": format_decimal(sc.market_low),
                    "market_high": format_decimal(sc.market_high),
                    "predicted_fair_price": format_decimal(pred.predicted_unit_price),
                    "lorry_arrivals": lorries,
                    "bay_occupancy_pct": bay_occ,
                    "spoilage_risk": classify_spoilage_risk(sid, spoilage),
                    "bay_stress": classify_bay_stress(bay_occ),
                }
            )
        return pulse

    def _require_scenario(self, scenario_id: str) -> PublicScenario:
        if scenario_id not in self.scenarios:
            raise KeyError(scenario_id)
        return self.scenarios[scenario_id]

    def overview(self, language: Language = "en") -> dict[str, object]:
        lang = _normalize_language(language)
        return {
            "dataset": {
                "market_rows": len(self.market_rows),
                "negotiation_rows": len(self.negotiation_rows),
                "commodities": len(self.scenarios),
                "districts": list(ALL_DISTRICTS),
                "currencies": ["USD", "ZiG"],
                "split": "80/20 stratified",
                "seed": SEED,
            },
            "models": {
                "price_forecaster": self.price_forecaster.metrics_dict(),
                "deal_classifier": self.deal_classifier.metrics_dict(),
                "anomaly_detector": self.anomaly_detector.metrics_dict(),
            },
            "smart_city_pulse": [dict(item) for item in self._smart_city_pulse],
            "nds2_kpis": _nds2_kpis(lang, self.price_forecaster.r2, self.deal_classifier.roc_auc),
            "advisory_disclaimer": _ADVISORY_DISCLAIMERS[lang],
        }

    def forecast(
        self,
        scenario_id: str,
        season_month: int,
        lorry_arrivals: int,
        rainfall_index: float,
        fuel_index: float,
        spoilage_hours: int,
        bay_occupancy_pct: int,
        language: Language = "en",
    ) -> dict[str, object]:
        lang = _normalize_language(language)
        sc = self._require_scenario(scenario_id)

        result = self.price_forecaster.predict(
            scenario=sc,
            season_month=season_month,
            lorry_arrivals=lorry_arrivals,
            rainfall_index=rainfall_index,
            fuel_index=fuel_index,
            spoilage_hours=spoilage_hours,
            bay_occupancy_pct=bay_occupancy_pct,
        )
        spoilage_risk = classify_spoilage_risk(sc.id, spoilage_hours)
        bay_stress = classify_bay_stress(bay_occupancy_pct)

        pred_str = format_decimal(result.predicted_unit_price)
        low_str = format_decimal(result.confidence_low)
        high_str = format_decimal(result.confidence_high)

        return {
            "scenario_id": sc.id,
            "item": sc.item,
            "unit": sc.unit,
            "currency": sc.currency,
            "predicted_unit_price": pred_str,
            "confidence_low": low_str,
            "confidence_high": high_str,
            "market_guide_low": format_decimal(sc.market_low),
            "market_guide_high": format_decimal(sc.market_high),
            "delta_vs_midpoint_pct": result.delta_vs_midpoint_pct,
            "spoilage_risk": spoilage_risk,
            "bay_stress": bay_stress,
            "advisory_summary": _forecast_summary(
                language=lang,
                scenario=sc,
                predicted_str=pred_str,
                low_str=low_str,
                high_str=high_str,
                spoilage_risk=spoilage_risk,
                bay_stress=bay_stress,
            ),
            "top_drivers": result.top_drivers,
        }

    def check_offer(
        self,
        scenario_id: str,
        proposed_unit_price: Decimal,
        quantity: int,
        role: RoleSide,
        turn_number: int = 1,
        language: Language = "en",
    ) -> dict[str, object]:
        lang = _normalize_language(language)
        sc = self._require_scenario(scenario_id)
        price_dec = to_advisory_decimal(proposed_unit_price)

        anomaly = self.anomaly_detector.evaluate(sc, price_dec, quantity)
        deal_prob = self.deal_classifier.predict_probability(
            scenario=sc,
            proposed_unit_price=price_dec,
            quantity=quantity,
            role=role,
            turn_number=turn_number,
        )

        if anomaly.is_anomaly or deal_prob < 0.35:
            posture: Posture = "risky"
        elif deal_prob >= 0.70:
            posture = "strong"
        else:
            posture = "balanced"

        advisory_msg = _offer_advisory_message(
            language=lang,
            scenario=sc,
            proposed_str=format_decimal(price_dec),
            quantity=quantity,
            anomaly_severity=anomaly.anomaly_severity,
            suspected_total_confusion=anomaly.suspected_total_confusion,
            suggested_unit_price=anomaly.suggested_unit_price,
            deal_probability=deal_prob,
        )

        return {
            "scenario_id": sc.id,
            "currency": sc.currency,
            "is_anomaly": anomaly.is_anomaly,
            "anomaly_severity": anomaly.anomaly_severity,
            "anomaly_score": anomaly.anomaly_score,
            "z_score": anomaly.z_score,
            "suspected_total_confusion": anomaly.suspected_total_confusion,
            "suggested_unit_price": anomaly.suggested_unit_price,
            "deal_probability": deal_prob,
            "posture": posture,
            "advisory_message": advisory_msg,
        }

    def dataset_sample(self, limit: int = 25, scenario_id: str | None = None) -> dict[str, object]:
        if scenario_id is not None:
            self._require_scenario(scenario_id)
            filtered = [row for row in self.market_rows if row["scenario_id"] == scenario_id]
        else:
            filtered = self.market_rows
        bounded_limit = max(1, min(int(limit), 100))
        sample = [dict(row) for row in filtered[:bounded_limit]]
        return {
            "total_rows": len(filtered),
            "returned_rows": len(sample),
            "columns": [dict(col) for col in MARKET_DATASET_SCHEMA],
            "rows": sample,
        }


_SERVICE_LOCK = threading.Lock()
_SERVICE_INSTANCE: MLIntelligenceService | None = None


def get_ml_service() -> MLIntelligenceService:
    """Return the thread-safe cached singleton MLIntelligenceService."""
    global _SERVICE_INSTANCE
    if _SERVICE_INSTANCE is not None:
        return _SERVICE_INSTANCE
    with _SERVICE_LOCK:
        if _SERVICE_INSTANCE is None:
            _SERVICE_INSTANCE = MLIntelligenceService()
        return _SERVICE_INSTANCE
