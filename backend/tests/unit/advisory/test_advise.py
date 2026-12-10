"""Seam 3: ``advise(public_brief, band) -> Advice``. Public inputs only; the result is a suggestion."""

from datetime import date
from decimal import Decimal

from app.advisory import advise
from app.domain.trading.brief import PublicBrief, Role
from app.domain.trading.money import Currency
from app.market.contracts import FairPriceBand


def _public(role: Role, unit: str = "kg", currency: Currency = Currency.USD) -> PublicBrief:
    return PublicBrief(scenario_id="T1", role=role, item="Maize grain", unit=unit, currency=currency,
                       market_low=Decimal("0.30"), market_high=Decimal("0.60"), market_guide="test guide",
                       max_qty=10, story="private story text")


def _band(low="0.40", mid="0.45", high="0.52", unit="kg", currency=Currency.USD) -> FairPriceBand:
    return FairPriceBand(commodity="maize grain (white)", market="Harare (Mbare)", unit=unit, currency=currency,
                         on=date(2026, 11, 1), low=Decimal(low), mid=Decimal(mid), high=Decimal(high),
                         coverage=Decimal("0.80"), model_version="test-1", provenance="WFP VAM (test)")


def test_buyer_is_advised_to_open_at_the_band_low():
    advice = advise(_public(Role.BUYER), _band())
    assert advice.applicable is True
    assert advice.suggested_opening == Decimal("0.40")


def test_seller_is_advised_to_open_at_the_band_high():
    assert advise(_public(Role.SELLER), _band()).suggested_opening == Decimal("0.52")


def test_band_in_another_currency_gives_no_anchor_and_no_conversion():
    """ADR-0003: a USD band says nothing usable about a ZiG brief."""
    advice = advise(_public(Role.BUYER, currency=Currency.ZIG), _band(currency=Currency.USD))
    assert advice.applicable is False
    assert advice.suggested_opening is None
    assert "currency" in advice.reason


def test_per_kg_band_is_scaled_to_a_kg_pack_brief_unit():
    # 50 kg bag: buyer 0.40 x 50 = 20.00, seller 0.52 x 50 = 26.00
    assert advise(_public(Role.BUYER, unit="50 kg bag"), _band()).suggested_opening == Decimal("20.00")
    assert advise(_public(Role.SELLER, unit="50 kg bag"), _band()).suggested_opening == Decimal("26.00")


def test_scaled_anchor_rounds_to_cents_in_our_favour():
    # 0.33 x 2.5 = 0.825: a buyer rounds down to 0.82, a seller rounds up to 0.83
    band = _band(low="0.33", mid="0.33", high="0.33")
    assert advise(_public(Role.BUYER, unit="2.5 kg pocket"), band).suggested_opening == Decimal("0.82")
    assert advise(_public(Role.SELLER, unit="2.5 kg pocket"), band).suggested_opening == Decimal("0.83")


def test_per_litre_band_is_scaled_to_a_litre_pack():
    band = _band(low="1.10", mid="1.20", high="1.30", unit="L")
    assert advise(_public(Role.BUYER, unit="2-litre bottle"), band).suggested_opening == Decimal("2.20")


def test_incomparable_units_give_no_anchor():
    advice = advise(_public(Role.BUYER, unit="crate"), _band())
    assert (advice.applicable, advice.suggested_opening, advice.reason) == (False, None, "unit_mismatch")


def test_advice_is_labelled_modelled_with_provenance_and_never_repeats_the_story():
    advice = advise(_public(Role.BUYER), _band())
    assert advice.basis == "modelled"
    assert advice.provenance == "WFP VAM (test)"
    assert advice.model_version == "test-1"
    for fragment in ("0.40", "0.52", "USD", "kg", "modelled", "WFP VAM (test)"):
        assert fragment in advice.text
    assert "private story" not in advice.text


def test_not_applicable_advice_still_explains_itself():
    advice = advise(_public(Role.BUYER, unit="crate"), _band())
    assert "unit" in advice.text.lower()
    assert advice.basis == "modelled"


def test_buyer_anchor_never_drops_below_one_cent():
    # 0.01 per kg in a 0.5 kg pack = 0.005, floored to 0.00: clamp to the 0.01 minimum price
    band = _band(low="0.01", mid="0.01", high="0.01")
    assert advise(_public(Role.BUYER, unit="0.5 kg pack"), band).suggested_opening == Decimal("0.01")
