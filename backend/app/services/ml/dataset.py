"""Deterministic SYNTHETIC Mbare Musika market & negotiation dataset generator (demo data, not recorded prices).

Reads ONLY public scenario metadata (id, item, unit, currency, market_low, market_high,
market_guide) from practice_briefs.json. Never accesses private trading limits or stories.
USD and ZiG commodities remain strictly in their native currencies with exact 2-dp Decimal
formatting.
"""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Literal

import numpy as np

from app.resources import default_briefs_path

SEED = 42
CENT = Decimal("0.01")
MARKET_ROW_COUNT = 3_000
NEGOTIATION_ROW_COUNT = 1_500

REPO_ROOT = Path(__file__).resolve().parents[4]
DATA_DIR = Path(__file__).resolve().parent / "data"
MARKET_CSV_PATH = DATA_DIR / "mbare_musika_market_dataset.csv"
NEGOTIATIONS_CSV_PATH = DATA_DIR / "mbare_musika_negotiations_dataset.csv"
DEFAULT_BRIEFS_PATH = default_briefs_path()

CurrencyCode = Literal["USD", "ZiG"]
SpoilageRisk = Literal["low", "medium", "high"]
BayStress = Literal["calm", "busy", "congested"]


def format_decimal(value: Decimal | int | float | str) -> str:
    """Format a non-binding advisory monetary value as an exact 2-dp Decimal string."""
    dec = value if isinstance(value, Decimal) else Decimal(str(value))
    return str(dec.quantize(CENT, rounding=ROUND_HALF_UP))


def to_advisory_decimal(value: Decimal | int | float | str) -> Decimal:
    """Quantize a non-binding advisory monetary value to exact 2-dp Decimal."""
    dec = value if isinstance(value, Decimal) else Decimal(str(value))
    return dec.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class PublicScenario:
    """Public wholesale commodity metadata from practice_briefs.json."""

    id: str
    item: str
    unit: str
    currency: CurrencyCode
    market_low: Decimal
    market_high: Decimal
    market_guide: str

    @property
    def market_midpoint(self) -> Decimal:
        return ((self.market_low + self.market_high) / Decimal("2")).quantize(CENT, rounding=ROUND_HALF_UP)

    @property
    def market_spread(self) -> Decimal:
        return (self.market_high - self.market_low).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class CommodityProfile:
    """Public agronomic and Mbare Musika wholesale bay profile per commodity."""

    scenario_id: str
    districts: tuple[str, ...]
    peak_harvest_month: int
    seasonal_amplitude: float
    lorry_mean: int
    lorry_std: float
    spoilage_mean: int
    spoilage_slope: float
    spoilage_medium_hours: int
    spoilage_high_hours: int
    bay_occupancy_mean: int


COMMODITY_PROFILES: dict[str, CommodityProfile] = {
    "MB01": CommodityProfile(
        scenario_id="MB01",
        districts=("Mutoko", "Marondera", "Goromonzi", "Domboshava"),
        peak_harvest_month=5,
        seasonal_amplitude=0.09,
        lorry_mean=34,
        lorry_std=14.0,
        spoilage_mean=26,
        spoilage_slope=0.0014,
        spoilage_medium_hours=30,
        spoilage_high_hours=60,
        bay_occupancy_mean=64,
    ),
    "MB02": CommodityProfile(
        scenario_id="MB02",
        districts=("Mutoko", "Domboshava", "Goromonzi", "Mazowe"),
        peak_harvest_month=8,
        seasonal_amplitude=0.14,
        lorry_mean=42,
        lorry_std=16.0,
        spoilage_mean=18,
        spoilage_slope=0.0028,
        spoilage_medium_hours=12,
        spoilage_high_hours=24,
        bay_occupancy_mean=78,
    ),
    "MB03": CommodityProfile(
        scenario_id="MB03",
        districts=("Mazowe", "Bindura", "Marondera", "Goromonzi"),
        peak_harvest_month=6,
        seasonal_amplitude=0.10,
        lorry_mean=28,
        lorry_std=12.0,
        spoilage_mean=36,
        spoilage_slope=0.0003,
        spoilage_medium_hours=60,
        spoilage_high_hours=96,
        bay_occupancy_mean=52,
    ),
    "MB04": CommodityProfile(
        scenario_id="MB04",
        districts=("Marondera", "Bindura", "Mazowe", "Mutoko"),
        peak_harvest_month=5,
        seasonal_amplitude=0.09,
        lorry_mean=22,
        lorry_std=10.0,
        spoilage_mean=32,
        spoilage_slope=0.0004,
        spoilage_medium_hours=60,
        spoilage_high_hours=96,
        bay_occupancy_mean=48,
    ),
    "MB05": CommodityProfile(
        scenario_id="MB05",
        districts=("Harare Wholesale", "Marondera", "Bindura"),
        peak_harvest_month=7,
        seasonal_amplitude=0.05,
        lorry_mean=30,
        lorry_std=12.0,
        spoilage_mean=24,
        spoilage_slope=0.0002,
        spoilage_medium_hours=72,
        spoilage_high_hours=100,
        bay_occupancy_mean=60,
    ),
    "MB06": CommodityProfile(
        scenario_id="MB06",
        districts=("Domboshava", "Mutoko", "Goromonzi", "Mazowe"),
        peak_harvest_month=9,
        seasonal_amplitude=0.12,
        lorry_mean=36,
        lorry_std=14.0,
        spoilage_mean=22,
        spoilage_slope=0.0016,
        spoilage_medium_hours=24,
        spoilage_high_hours=48,
        bay_occupancy_mean=72,
    ),
    "MB07": CommodityProfile(
        scenario_id="MB07",
        districts=("Domboshava", "Goromonzi", "Mazowe"),
        peak_harvest_month=7,
        seasonal_amplitude=0.13,
        lorry_mean=40,
        lorry_std=15.0,
        spoilage_mean=16,
        spoilage_slope=0.0026,
        spoilage_medium_hours=12,
        spoilage_high_hours=30,
        bay_occupancy_mean=74,
    ),
    "MB08": CommodityProfile(
        scenario_id="MB08",
        districts=("Marondera", "Goromonzi", "Bindura"),
        peak_harvest_month=4,
        seasonal_amplitude=0.1,
        lorry_mean=28,
        lorry_std=11.0,
        spoilage_mean=30,
        spoilage_slope=0.0008,
        spoilage_medium_hours=48,
        spoilage_high_hours=84,
        bay_occupancy_mean=58,
    ),
    "MB09": CommodityProfile(
        scenario_id="MB09",
        districts=("Mutoko", "Bindura", "Mazowe", "Harare Wholesale"),
        peak_harvest_month=5,
        seasonal_amplitude=0.07,
        lorry_mean=18,
        lorry_std=8.0,
        spoilage_mean=36,
        spoilage_slope=0.0002,
        spoilage_medium_hours=72,
        spoilage_high_hours=110,
        bay_occupancy_mean=46,
    ),
    "MB10": CommodityProfile(
        scenario_id="MB10",
        districts=("Mutoko", "Marondera", "Domboshava"),
        peak_harvest_month=6,
        seasonal_amplitude=0.11,
        lorry_mean=26,
        lorry_std=10.0,
        spoilage_mean=28,
        spoilage_slope=0.001,
        spoilage_medium_hours=36,
        spoilage_high_hours=72,
        bay_occupancy_mean=56,
    ),
}

ALL_DISTRICTS: tuple[str, ...] = (
    "Bindura",
    "Domboshava",
    "Goromonzi",
    "Harare Wholesale",
    "Marondera",
    "Mazowe",
    "Mutoko",
)

MARKET_DATASET_COLUMNS: tuple[str, ...] = (
    "record_id",
    "date",
    "scenario_id",
    "item",
    "unit",
    "currency",
    "district_origin",
    "season_month",
    "lorry_arrivals",
    "rainfall_index",
    "fuel_index",
    "spoilage_hours",
    "bay_occupancy_pct",
    "market_low",
    "market_high",
    "clearing_price",
    "spoilage_risk",
    "bay_stress",
)

NEGOTIATION_DATASET_COLUMNS: tuple[str, ...] = (
    "negotiation_id",
    "scenario_id",
    "role",
    "turn_number",
    "proposed_price",
    "quantity",
    "market_midpoint",
    "market_spread",
    "pct_from_midpoint",
    "spoilage_hours",
    "agreed",
)

MARKET_DATASET_SCHEMA: list[dict[str, str]] = [
    {"name": "record_id", "description": "Unique Mbare Musika observation ID (MM-0001..MM-3000)."},
    {"name": "date", "description": "Observation date in ISO-8601 format (YYYY-MM-DD)."},
    {"name": "scenario_id", "description": "Public commodity identifier (MB01..MB10)."},
    {"name": "item", "description": "Agricultural commodity traded at Mbare Musika."},
    {"name": "unit", "description": "Standard wholesale unit (pocket, crate, bag, bucket, bottle)."},
    {"name": "currency", "description": "Native settlement currency (USD or ZiG; never converted)."},
    {"name": "district_origin", "description": "Zimbabwean farming or wholesale supply district."},
    {"name": "season_month", "description": "Calendar month (1-12) capturing Zimbabwe crop seasonality."},
    {"name": "lorry_arrivals", "description": "Morning wholesale lorry arrivals supplying the commodity bay."},
    {"name": "rainfall_index", "description": "Regional rainfall index (1.0 normal, <0.6 drought, >1.4 heavy rain)."},
    {"name": "fuel_index", "description": "Transport fuel cost index relative to 1.0 baseline."},
    {"name": "spoilage_hours", "description": "Hours elapsed since harvest or wholesale bay staging."},
    {"name": "bay_occupancy_pct", "description": "Harare Mbare Musika wholesale bay occupancy percentage (0-100)."},
    {"name": "market_low", "description": "Illustrative demo market-guide low unit price (2-dp Decimal)."},
    {"name": "market_high", "description": "Illustrative demo market-guide high unit price (2-dp Decimal)."},
    {"name": "clearing_price", "description": "Simulated wholesale clearing unit price (synthetic, 2-dp Decimal)."},
    {"name": "spoilage_risk", "description": "Perishability urgency tier (low, medium, high)."},
    {"name": "bay_stress", "description": "Smart City bay congestion tier (calm <55, busy 55-80, congested >80)."},
]


def classify_bay_stress(bay_occupancy_pct: int | float) -> BayStress:
    """Classify Mbare Musika bay occupancy into Smart City congestion tiers."""
    if bay_occupancy_pct < 55:
        return "calm"
    if bay_occupancy_pct <= 80:
        return "busy"
    return "congested"


def classify_spoilage_risk(scenario_id: str, spoilage_hours: int | float) -> SpoilageRisk:
    """Classify post-harvest perishability risk for a given commodity and elapsed hours."""
    profile = COMMODITY_PROFILES.get(scenario_id)
    med = profile.spoilage_medium_hours if profile is not None else 24
    high = profile.spoilage_high_hours if profile is not None else 48
    if spoilage_hours >= high:
        return "high"
    if spoilage_hours >= med:
        return "medium"
    return "low"


def load_public_scenarios(briefs_path: Path | None = None) -> dict[str, PublicScenario]:
    """Load ONLY public market fields from practice_briefs.json."""
    path = briefs_path or DEFAULT_BRIEFS_PATH
    raw = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    scenarios: dict[str, PublicScenario] = {}
    for entry in raw["scenarios"]:
        currency = str(entry["currency"])
        if currency not in ("USD", "ZiG"):
            raise ValueError(f"Unsupported currency in public scenario: {currency}")
        sc = PublicScenario(
            id=str(entry["id"]),
            item=str(entry["item"]),
            unit=str(entry["unit"]),
            currency=currency,  # type: ignore[arg-type]
            market_low=to_advisory_decimal(entry["market_low"]),
            market_high=to_advisory_decimal(entry["market_high"]),
            market_guide=str(entry["market_guide"]),
        )
        scenarios[sc.id] = sc
    return scenarios


load_practice_briefs = load_public_scenarios


def _generate_market_rows(
    scenarios: dict[str, PublicScenario],
    seed: int = SEED,
) -> list[dict[str, str | int | float]]:
    """Generate 3,000 realistic seasonally structured Mbare Musika wholesale rows."""
    rng = np.random.default_rng(seed)
    scenario_ids = sorted(scenarios.keys())
    rows_per_scenario = MARKET_ROW_COUNT // len(scenario_ids)
    start_date = date(2025, 10, 1)
    span_days = 433  # 2025-10-01 through 2026-12-08 (late 2025 -> Jan 2026 -> present)

    rows: list[dict[str, str | int | float]] = []
    record_idx = 1

    for sid in scenario_ids:
        sc = scenarios[sid]
        profile = COMMODITY_PROFILES[sid]
        midpoint = float(sc.market_midpoint)

        for i in range(rows_per_scenario):
            day_offset = int((i * span_days) / rows_per_scenario) + int(rng.integers(0, 3))
            obs_date = start_date + timedelta(days=min(day_offset, span_days))
            month = obs_date.month
            district = str(profile.districts[int(rng.integers(0, len(profile.districts)))])

            # Seasonal supply shifts: more lorries near peak harvest, fewer in lean months.
            harvest_cos = math.cos(2.0 * math.pi * (month - profile.peak_harvest_month) / 12.0)
            lorry_raw = rng.normal(profile.lorry_mean + 9.0 * harvest_cos, profile.lorry_std)
            lorry_arrivals = int(np.clip(round(lorry_raw), 4, 115))

            # Zimbabwe rainy season (Nov-Mar) has higher rainfall variance than dry winter.
            rain_base = 1.15 if month in (11, 12, 1, 2, 3) else 0.88
            rainfall_index = round(float(np.clip(rng.normal(rain_base, 0.34), 0.15, 1.95)), 2)

            # Fuel cost index drifts realistically around 1.0..1.35.
            fuel_index = round(float(np.clip(rng.normal(1.08, 0.22), 0.60, 2.25)), 2)

            # Elapsed post-harvest / bay staging hours.
            spoilage_hours = int(np.clip(round(rng.gamma(shape=2.2, scale=profile.spoilage_mean / 2.2)), 1, 115))

            # Bay occupancy correlates positively with lorry arrivals plus local congestion noise.
            bay_occ_raw = profile.bay_occupancy_mean + 0.52 * (lorry_arrivals - profile.lorry_mean) + rng.normal(0, 14)
            bay_occupancy_pct = int(np.clip(round(bay_occ_raw), 10, 99))

            # Economic price ratio centered around 1.0 * market_midpoint.
            seasonal_term = -(profile.seasonal_amplitude * 1.15) * harvest_cos
            lorry_term = -0.0058 * (lorry_arrivals - profile.lorry_mean)
            rain_stress_term = 0.19 * (abs(rainfall_index - 1.0) ** 1.30)
            fuel_term = 0.22 * (fuel_index - 1.0)
            spoilage_term = -(profile.spoilage_slope * 1.25) * spoilage_hours
            bay_term = 0.0018 * (bay_occupancy_pct - 55.0)
            noise = float(rng.normal(0.0, 0.015))

            ratio = 1.0 + seasonal_term + lorry_term + rain_stress_term + fuel_term + spoilage_term + bay_term + noise
            ratio = float(np.clip(ratio, 0.66, 1.36))

            # Inject ~3% realistic wholesale anomalies (gluts, panic spikes, misquoted prices)
            # so the anomaly detector has realistic evaluation signal while R^2 stays strong.
            if rng.random() < 0.03:
                ratio = float(rng.uniform(1.40, 1.54)) if rng.random() < 0.55 else float(rng.uniform(0.56, 0.64))

            clearing_dec = to_advisory_decimal(Decimal(str(round(midpoint * ratio, 4))))
            spoilage_risk = classify_spoilage_risk(sid, spoilage_hours)
            bay_stress = classify_bay_stress(bay_occupancy_pct)

            rows.append(
                {
                    "record_id": f"MM-{record_idx:04d}",
                    "date": obs_date.isoformat(),
                    "scenario_id": sid,
                    "item": sc.item,
                    "unit": sc.unit,
                    "currency": sc.currency,
                    "district_origin": district,
                    "season_month": month,
                    "lorry_arrivals": lorry_arrivals,
                    "rainfall_index": rainfall_index,
                    "fuel_index": fuel_index,
                    "spoilage_hours": spoilage_hours,
                    "bay_occupancy_pct": bay_occupancy_pct,
                    "market_low": format_decimal(sc.market_low),
                    "market_high": format_decimal(sc.market_high),
                    "clearing_price": format_decimal(clearing_dec),
                    "spoilage_risk": spoilage_risk,
                    "bay_stress": bay_stress,
                }
            )
            record_idx += 1

    return rows


def _generate_negotiation_rows(
    scenarios: dict[str, PublicScenario],
    seed: int = SEED + 100,
) -> list[dict[str, str | int | float]]:
    """Generate 1,500 public-feature negotiation turn outcomes."""
    rng = np.random.default_rng(seed)
    scenario_ids = sorted(scenarios.keys())
    rows_per_scenario = NEGOTIATION_ROW_COUNT // len(scenario_ids)

    rows: list[dict[str, str | int | float]] = []
    neg_idx = 1

    for sid in scenario_ids:
        sc = scenarios[sid]
        midpoint = float(sc.market_midpoint)
        spread = float(sc.market_spread)

        for _ in range(rows_per_scenario):
            role = "buyer" if rng.random() < 0.5 else "seller"
            turn_number = int(rng.integers(1, 11))
            quantity = int(rng.integers(2, 36))
            spoilage_hours = int(rng.integers(2, 73))

            # Mix of realistic in-band offers, aggressive offers, and ~10% extreme outliers
            # (including total-vs-unit fat-finger spikes) so the classifier learns full coverage.
            draw = float(rng.random())
            if draw < 0.06:
                # Extreme high / fat-finger style offers
                pct = float(rng.uniform(55.0, 260.0))
            elif draw < 0.11:
                # Extreme lowball offers
                pct = float(rng.uniform(-68.0, -40.0))
            else:
                # Realistic wholesale negotiation distribution centered slightly favorably per role
                center = -5.0 if role == "buyer" else 5.0
                pct = float(np.clip(rng.normal(center, 22.0), -48.0, 52.0))

            proposed_float = max(0.25, midpoint * (1.0 + pct / 100.0))
            proposed_dec = to_advisory_decimal(Decimal(str(round(proposed_float, 4))))
            actual_pct = round((float(proposed_dec) - midpoint) / midpoint * 100.0, 2)
            abs_pct = abs(actual_pct)

            # Positive signed_generosity means more favorable to counterparty.
            signed_generosity = actual_pct if role == "buyer" else -actual_pct

            # Logistic ground-truth probability with strong, realistic market signal.
            if abs_pct >= 52.0:
                agreed_prob = 0.02
            else:
                logit = (
                    2.10
                    + 0.115 * signed_generosity
                    - 0.055 * abs_pct
                    - 0.0024 * (max(0.0, abs_pct - 20.0) ** 2)
                    + 0.16 * min(turn_number, 6)
                    + 0.011 * spoilage_hours
                    - 0.014 * max(0, quantity - 18)
                )
                agreed_prob = 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, logit))))

            agreed = 1 if rng.random() < agreed_prob else 0

            rows.append(
                {
                    "negotiation_id": f"NEG-{neg_idx:04d}",
                    "scenario_id": sid,
                    "role": role,
                    "turn_number": turn_number,
                    "proposed_price": format_decimal(proposed_dec),
                    "quantity": quantity,
                    "market_midpoint": format_decimal(sc.market_midpoint),
                    "market_spread": format_decimal(Decimal(str(round(spread, 2)))),
                    "pct_from_midpoint": actual_pct,
                    "spoilage_hours": spoilage_hours,
                    "agreed": agreed,
                }
            )
            neg_idx += 1

    return rows


def generate_datasets(
    briefs_path: Path | None = None,
    market_csv_path: Path | None = None,
    negotiations_csv_path: Path | None = None,
    seed: int = SEED,
) -> tuple[Path, Path]:
    """Generate both Mbare Musika CSV datasets deterministically and write them to disk."""
    scenarios = load_public_scenarios(briefs_path)
    m_path = market_csv_path or MARKET_CSV_PATH
    n_path = negotiations_csv_path or NEGOTIATIONS_CSV_PATH
    m_path.parent.mkdir(parents=True, exist_ok=True)
    n_path.parent.mkdir(parents=True, exist_ok=True)

    market_rows = _generate_market_rows(scenarios, seed=seed)
    with m_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=MARKET_DATASET_COLUMNS)
        writer.writeheader()
        writer.writerows(market_rows)

    negotiation_rows = _generate_negotiation_rows(scenarios, seed=seed + 100)
    with n_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=NEGOTIATION_DATASET_COLUMNS)
        writer.writeheader()
        writer.writerows(negotiation_rows)

    return m_path, n_path


def load_market_rows(csv_path: Path | None = None) -> list[dict[str, str | int | float]]:
    """Load the Mbare Musika market dataset from CSV with typed numeric fields and string money."""
    path = csv_path or MARKET_CSV_PATH
    if not path.exists():
        generate_datasets(market_csv_path=path)
    rows: list[dict[str, str | int | float]] = []
    with path.open("r", encoding="utf-8", newline="") as fh:
        for raw in csv.DictReader(fh):
            rows.append(
                {
                    "record_id": raw["record_id"],
                    "date": raw["date"],
                    "scenario_id": raw["scenario_id"],
                    "item": raw["item"],
                    "unit": raw["unit"],
                    "currency": raw["currency"],
                    "district_origin": raw["district_origin"],
                    "season_month": int(raw["season_month"]),
                    "lorry_arrivals": int(raw["lorry_arrivals"]),
                    "rainfall_index": float(raw["rainfall_index"]),
                    "fuel_index": float(raw["fuel_index"]),
                    "spoilage_hours": int(raw["spoilage_hours"]),
                    "bay_occupancy_pct": int(raw["bay_occupancy_pct"]),
                    "market_low": format_decimal(raw["market_low"]),
                    "market_high": format_decimal(raw["market_high"]),
                    "clearing_price": format_decimal(raw["clearing_price"]),
                    "spoilage_risk": raw["spoilage_risk"],
                    "bay_stress": raw["bay_stress"],
                }
            )
    return rows


def load_negotiation_rows(csv_path: Path | None = None) -> list[dict[str, str | int | float]]:
    """Load the Mbare Musika negotiation outcomes dataset from CSV."""
    path = csv_path or NEGOTIATIONS_CSV_PATH
    if not path.exists():
        generate_datasets(negotiations_csv_path=path)
    rows: list[dict[str, str | int | float]] = []
    with path.open("r", encoding="utf-8", newline="") as fh:
        for raw in csv.DictReader(fh):
            rows.append(
                {
                    "negotiation_id": raw["negotiation_id"],
                    "scenario_id": raw["scenario_id"],
                    "role": raw["role"],
                    "turn_number": int(raw["turn_number"]),
                    "proposed_price": format_decimal(raw["proposed_price"]),
                    "quantity": int(raw["quantity"]),
                    "market_midpoint": format_decimal(raw["market_midpoint"]),
                    "market_spread": format_decimal(raw["market_spread"]),
                    "pct_from_midpoint": float(raw["pct_from_midpoint"]),
                    "spoilage_hours": int(raw["spoilage_hours"]),
                    "agreed": int(raw["agreed"]),
                }
            )
    return rows
