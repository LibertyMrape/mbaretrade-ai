"""Synthetic demo price feed for Zimbabwe markets (Oct 2025 – Dec 2026).

These are NOT recorded prices. The series are generated deterministically (base level x seasonal
curve x small ripple x drift) for Mbare (Harare), Bulawayo, Mutare, Gweru and Masvingo, so the
market, logistics and SMS features work offline when the WFP artifact is absent. Base levels are
rough placeholders; replace this module with a real feed before relying on the numbers.
USD and ZiG series are strictly separate and never converted (ADR-0003). Advisory only —
never touches private negotiation limits or reservation prices.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from functools import lru_cache
from pathlib import Path

from app.domain.trading.money import CENT, Currency
from app.market.contracts import PriceObservation
from app.market.data import PriceTable
from app.market.model import PriceModel, fit, save_model

FEED_START = date(2025, 10, 1)
FEED_END = date(2026, 12, 8)
RECENT_PROVENANCE = "Synthetic demo series (Oct 2025-Dec 2026), not recorded prices"
RECENT_MODEL_VERSION = "zim-market-hgbq-2026-v1"

# (commodity, unit, currency, base_price_in_mbare, peak_harvest_month, seasonal_amp)
_SERIES_SPECS: tuple[tuple[str, str, Currency, float, int, float], ...] = (
    ("maize", "20 kg bucket", Currency.USD, 12.50, 6, 0.11),
    ("maize", "20 kg bucket", Currency.ZIG, 345.00, 6, 0.12),
    ("maize meal (white, roller)", "10 kg bag", Currency.USD, 7.40, 6, 0.07),
    ("potatoes", "15 kg pocket", Currency.USD, 13.80, 5, 0.10),
    ("potatoes", "15 kg pocket", Currency.ZIG, 380.00, 5, 0.11),
    ("tomatoes", "20 kg crate", Currency.USD, 16.20, 8, 0.15),
    ("tomatoes", "20 kg crate", Currency.ZIG, 460.00, 8, 0.16),
    ("beans (sugar)", "50 kg bag", Currency.USD, 82.00, 5, 0.08),
    ("beans (sugar)", "50 kg bag", Currency.ZIG, 2260.00, 5, 0.09),
    ("cooking oil", "2-litre bottle", Currency.USD, 4.10, 7, 0.05),
    ("cooking oil", "2-litre bottle", Currency.ZIG, 114.00, 7, 0.06),
    ("onions", "10 kg pocket", Currency.USD, 9.40, 9, 0.12),
    ("onions", "10 kg pocket", Currency.ZIG, 258.00, 9, 0.12),
)

# Regional Zimbabwe wholesale markets and realistic transport differential vs Mbare Musika.
_MARKETS: tuple[tuple[str, float], ...] = (
    ("Mbare", 1.00),
    ("Bulawayo", 1.05),
    ("Mutare", 1.02),
    ("Gweru", 1.03),
    ("Masvingo", 1.04),
)


def _weekly_dates(start: date = FEED_START, end: date = FEED_END) -> tuple[date, ...]:
    out: list[date] = []
    cur = start
    while cur <= end:
        out.append(cur)
        cur += timedelta(days=7)
    if out and out[-1] < end:
        out.append(end)
    return tuple(out)


def build_recent_price_table(start: date = FEED_START, end: date = FEED_END) -> PriceTable:
    """Build a deterministic Oct 2025 – Dec 2026 Zimbabwe retail/wholesale PriceTable."""
    dates = _weekly_dates(start, end)
    observations: list[PriceObservation] = []

    for m_idx, (market, m_factor) in enumerate(_MARKETS):
        for s_idx, (commodity, unit, currency, base, peak_month, amp) in enumerate(_SERIES_SPECS):
            for d_idx, obs_date in enumerate(dates):
                # Smooth harvest seasonality + mild deterministic weekly market ripple.
                angle = 2.0 * math.pi * (obs_date.month - peak_month) / 12.0
                seasonal = -amp * math.cos(angle)
                ripple = 0.025 * math.sin(0.65 * d_idx + 1.3 * s_idx + 0.9 * m_idx)
                drift = 0.015 * (d_idx / max(1, len(dates) - 1))
                raw_price = max(0.25, base * m_factor * (1.0 + seasonal + ripple + drift))
                price = Decimal(f"{raw_price:.4f}").quantize(CENT, rounding=ROUND_HALF_EVEN)
                observations.append(
                    PriceObservation(
                        observed_on=obs_date,
                        market=market,
                        commodity=commodity,
                        unit=unit,
                        currency=currency,
                        price=price,
                        source=RECENT_PROVENANCE,
                    )
                )

    return PriceTable(
        observations=tuple(observations),
        rows_read=len(observations),
        excluded={},
        source=RECENT_PROVENANCE,
    )


@lru_cache(maxsize=1)
def build_recent_price_model() -> PriceModel:
    """Fit and cache a deterministic Oct 2025 – Dec 2026 PriceModel."""
    table = build_recent_price_table()
    model = fit(
        table,
        model_version=RECENT_MODEL_VERSION,
        provenance=RECENT_PROVENANCE,
        random_state=42,
    )
    model.metadata.update(
        {
            "dataset": "mbare_musika_recent_feed_2025_2026",
            "rows_read": table.rows_read,
            "rows_kept": len(table.observations),
            "window": f"{FEED_START.isoformat()}..{FEED_END.isoformat()}",
        }
    )
    return model


def persist_recent_price_model(out_path: Path | None = None) -> Path:
    """Train and persist the Oct 2025 – Dec 2026 price model to data/wfp/models/price_model.joblib."""
    from app.market.service import DEFAULT_MODEL_PATH, reset_cache

    target = out_path or DEFAULT_MODEL_PATH
    model = build_recent_price_model()
    saved = save_model(model, target)
    reset_cache()
    return saved


if __name__ == "__main__":
    dest = persist_recent_price_model()
    m = build_recent_price_model()
    print(f"Saved recent model ({m.trained_on[0]} -> {m.trained_on[1]}, {m.n_train_rows} rows) -> {dest}")
