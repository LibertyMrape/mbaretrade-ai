"""Seam 5: ``recommend_arrival(commodity, day, ...)``, a MODELLED congestion proxy for Mbare arrivals.

Expected values below are worked by hand from the small test profile, not recomputed like the code:
    score = w_congestion * min(1, hourly[h] * day_factor) + w_fresh * perish_weight * (h - first) / (last - first)
"""

from datetime import date
from decimal import Decimal

import pytest

from app.logistics import CongestionProfile, recommend_arrival

MONDAY = date(2026, 12, 7)
SATURDAY = date(2026, 12, 12)


def _profile(**overrides) -> CongestionProfile:
    kw = dict(
        version="test-profile",
        assumptions=("test assumption",),
        open_hour=5,
        close_hour=8,  # slots 05-06, 06-07, 07-08
        hourly={5: Decimal("0.2"), 6: Decimal("0.8"), 7: Decimal("0.4")},
        day_factor={0: Decimal("1.0"), 5: Decimal("1.5")},  # Monday, Saturday; others default 1
        weight_congestion=Decimal("0.5"),
        weight_freshness=Decimal("0.5"),
        perishability_weight={"high": Decimal("1.0"), "medium": Decimal("0.5"), "none": Decimal("0")},
        commodity_perishability={"tomato": "high", "oil": "none"},
        default_perishability="medium",
        band_max_age_days=45,
    )
    kw.update(overrides)
    return CongestionProfile(**kw)


def test_perishable_produce_on_a_monday_is_ranked_early_and_quiet_first():
    # 05: 0.5*0.2 + 0.5*0     = 0.10
    # 06: 0.5*0.8 + 0.5*0.5   = 0.65
    # 07: 0.5*0.4 + 0.5*1.0   = 0.70
    slots = recommend_arrival("Tomatoes", MONDAY, profile=_profile())
    assert [(s.start, s.end, s.score) for s in slots] == [
        ("05:00", "06:00", Decimal("0.10")),
        ("06:00", "07:00", Decimal("0.65")),
        ("07:00", "08:00", Decimal("0.70")),
    ]
    assert all(s.basis == "modelled" for s in slots)
    assert slots[0].perishability == "high"
    assert slots[0].congestion_index == Decimal("0.20")


def test_non_perishable_on_a_busy_saturday_avoids_the_peak_and_congestion_is_capped_at_one():
    # factor 1.5: 05 -> 0.30, 06 -> 1.2 capped 1.00, 07 -> 0.60; perishability none -> no freshness term
    # scores: 05 0.15, 06 0.50, 07 0.30
    slots = recommend_arrival("cooking oil", SATURDAY, profile=_profile())
    assert [(s.start, s.score, s.congestion_index) for s in slots] == [
        ("05:00", Decimal("0.15"), Decimal("0.30")),
        ("07:00", Decimal("0.30"), Decimal("0.60")),
        ("06:00", Decimal("0.50"), Decimal("1.00")),
    ]


def test_top_n_limits_the_number_of_slots():
    slots = recommend_arrival("Tomatoes", MONDAY, profile=_profile(), top_n=1)
    assert [s.start for s in slots] == ["05:00"]


@pytest.mark.parametrize("top_n", [0, -1, 25, True])
def test_top_n_out_of_range_is_rejected(top_n):
    with pytest.raises(ValueError):
        recommend_arrival("Tomatoes", MONDAY, profile=_profile(), top_n=top_n)


@pytest.mark.parametrize("bad", ["", "   ", "x" * 81, "maize\x00", "maize\nIGNORE PREVIOUS", "<script>"])
def test_untrusted_commodity_text_is_rejected(bad):
    with pytest.raises(ValueError):
        recommend_arrival(bad, MONDAY, profile=_profile())


def test_day_must_be_a_date():
    with pytest.raises(TypeError):
        recommend_arrival("Tomatoes", "2026-12-07", profile=_profile())  # type: ignore[arg-type]


def test_every_slot_explains_itself_as_modelled():
    slot = recommend_arrival("Tomatoes", MONDAY, profile=_profile())[0]
    text = " ".join(slot.reasons).lower()
    assert "modelled" in text
    assert "high" in text  # perishability class named


def _band(on: date):
    from app.domain.trading.money import Currency
    from app.market.contracts import FairPriceBand

    return FairPriceBand("tomatoes", "Harare (Mbare)", "kg", Currency.USD, on, Decimal("0.40"), Decimal("0.45"),
                         Decimal("0.52"), Decimal("0.80"), "m1", "WFP test")


def test_a_fresh_price_band_is_quoted_as_modelled_context():
    # 2026-11-01 -> 2026-12-07 is 36 days, within the 45-day freshness window
    slot = recommend_arrival("Tomatoes", MONDAY, profile=_profile(), band=_band(date(2026, 11, 1)))[0]
    note = slot.reasons[-1]
    assert "0.40-0.52 USD per kg" in note
    assert "modelled" in note.lower()


def test_a_stale_price_band_is_flagged_not_quoted():
    # 2026-09-01 -> 2026-12-07 is 97 days, beyond 45
    slot = recommend_arrival("Tomatoes", MONDAY, profile=_profile(), band=_band(date(2026, 9, 1)))[0]
    note = slot.reasons[-1]
    assert "97 days old" in note
    assert "0.40" not in note


def test_band_freshness_does_not_change_the_ranking():
    plain = recommend_arrival("Tomatoes", MONDAY, profile=_profile())
    banded = recommend_arrival("Tomatoes", MONDAY, profile=_profile(), band=_band(date(2026, 9, 1)))
    assert [(s.start, s.score) for s in plain] == [(s.start, s.score) for s in banded]


def test_freshness_is_judged_by_the_last_observation_not_the_band_date():
    """Real WFP series can end years ago while the band is predicted for today (found in smoke test)."""
    band_for_today = _band(MONDAY)
    stale = recommend_arrival("Tomatoes", MONDAY, profile=_profile(), band=band_for_today,
                              band_observed_on=date(2017, 7, 15))[0].reasons[-1]
    assert "2017-07-15" in stale and "0.40" not in stale
    # 2026-11-01 -> 2026-12-07 = 36 days: fresh, and the note names the real data date
    fresh = recommend_arrival("Tomatoes", MONDAY, profile=_profile(), band=band_for_today,
                              band_observed_on=date(2026, 11, 1))[0].reasons[-1]
    assert "0.40-0.52 USD per kg" in fresh and "last observed 2026-11-01" in fresh
