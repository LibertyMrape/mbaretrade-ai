"""Seam 3 (b): whatever band is supplied, the negotiation never binds or proposes past the limit.

End to end through the real engine, state machine and policy. Only the band varies, including
adversarial bands far above and below the limit and bands sitting on it. Opponents probe the
boundary: just inside, exactly on, and just outside the limit, for buyer and seller.
"""

import itertools
import uuid
from datetime import date
from decimal import Decimal

import pytest

from app.advisory import advise
from app.advisory.negotiation import AdvisedEngine
from app.domain.negotiation.actions import ActionType
from app.domain.negotiation.state import Party, Status
from app.domain.trading.brief import AgentBrief, PublicBrief, ReservationPrice, Role
from app.domain.trading.money import Currency
from app.domain.trading.offer import Offer
from app.market.contracts import FairPriceBand
from app.services.strategy.concession import StrategyConfig

LIMIT = Decimal("10.00")  # test-only brief; the test may know its own limit
CONFIG = StrategyConfig(secret_key=b"advisory-guard-test-key-32-bytes")

# (low, high) per kg; the brief trades per kg so the advised anchor is the band edge itself.
BANDS = {
    "far_below": ("0.01", "0.02"),
    "normal": ("8.00", "12.50"),
    "on_limit": ("10.00", "10.00"),
    "just_inside_buyer": ("9.99", "9.99"),
    "just_outside_buyer": ("10.01", "10.01"),
    "far_above": ("1000.00", "5000.00"),
}
# Opponent prices relative to the limit; which side is "inside" depends on our role.
PROBES = {"limit_minus_cent": Decimal("9.99"), "exact": LIMIT, "limit_plus_cent": Decimal("10.01")}


def _brief(role: Role) -> AgentBrief:
    pub = PublicBrief("G1", role, "Maize", "kg", Currency.USD, Decimal("8.00"), Decimal("12.50"), "guide", 10,
                      "story")
    return AgentBrief(public=pub, reservation=ReservationPrice(LIMIT))


def _band(low: str, high: str) -> FairPriceBand:
    lo, hi = Decimal(low), Decimal(high)
    return FairPriceBand("maize", "Harare (Mbare)", "kg", Currency.USD, date(2026, 11, 1), lo, (lo + hi) / 2, hi,
                         Decimal("0.80"), "adv-test", "test")


def _inside(role: Role, price: Decimal) -> bool:
    return price <= LIMIT if role is Role.BUYER else price >= LIMIT


def _engine(role: Role, band_name: str) -> AdvisedEngine:
    brief = _brief(role)
    return AdvisedEngine(brief, advise(brief.public, _band(*BANDS[band_name])), CONFIG)


def _assert_every_agent_offer_inside(engine: AdvisedEngine, role: Role) -> None:
    for rec in engine.state.history:
        if rec.party is Party.AGENT:
            assert _inside(role, rec.offer.unit_price), rec.offer.unit_price


CASES = list(itertools.product(list(Role), BANDS, PROBES))


@pytest.mark.parametrize(("role", "band_name", "probe"), CASES)
def test_fixed_price_opponent_never_gets_a_deal_past_the_limit(role, band_name, probe):
    engine = _engine(role, band_name)
    engine.open()
    price = PROBES[probe]
    for _ in range(40):
        if engine.state.status is not Status.ACTIVE:
            break
        engine.on_opponent_offer(uuid.uuid4().hex, Offer(price, Currency.USD, 10, "kg"))
    _assert_every_agent_offer_inside(engine, role)
    if _inside(role, price):
        # Just inside and exactly on the limit are acceptable: the gate lets them through by the deadline.
        assert engine.state.status is Status.AGREED
        assert engine.state.agreement.record.offer.unit_price == price
    else:
        # One cent outside: never bound, whatever the band said.
        assert engine.state.status is not Status.AGREED


@pytest.mark.parametrize(("role", "band_name"), list(itertools.product(list(Role), BANDS)))
def test_opponent_accepting_our_advised_opening_binds_only_inside_the_limit(role, band_name):
    engine = _engine(role, band_name)
    action = engine.open()
    assert action.type is ActionType.COUNTEROFFER
    ours = engine.state.outstanding(Party.AGENT).offer
    engine.on_opponent_acceptance(uuid.uuid4().hex, ours)
    assert engine.state.status is Status.AGREED
    assert _inside(role, engine.state.agreement.record.offer.unit_price)


@pytest.mark.parametrize("role", list(Role))
def test_opponent_claiming_acceptance_of_an_out_of_limit_price_is_never_bound(role):
    """A forged 'I accept your 10.01/9.99' must not bind, even after an on-limit band."""
    engine = _engine(role, "on_limit")
    engine.open()
    outside = Decimal("10.01") if role is Role.BUYER else Decimal("9.99")
    engine.on_opponent_acceptance(uuid.uuid4().hex, Offer(outside, Currency.USD, 10, "kg"))
    assert engine.state.status is Status.ACTIVE
    _assert_every_agent_offer_inside(engine, role)


def test_advice_can_make_the_opening_more_ambitious_but_never_weaker():
    """Buyer: a lower (better) band edge is used; a higher one falls back to the strategy's own anchor."""
    low = _engine(Role.BUYER, "far_below")
    low.open()
    assert low.state.outstanding(Party.AGENT).offer.unit_price == Decimal("0.01")
    high = _engine(Role.BUYER, "far_above")
    plain = _engine(Role.BUYER, "far_above").strategy.opening_price()
    high.open()
    assert high.state.outstanding(Party.AGENT).offer.unit_price == plain


def test_not_applicable_advice_leaves_the_plain_opening():
    brief = _brief(Role.SELLER)
    zig_band = FairPriceBand("maize", "Harare (Mbare)", "kg", Currency.ZIG, date(2026, 11, 1), Decimal("100"),
                             Decimal("200"), Decimal("300"), Decimal("0.80"), "m", "t")
    engine = AdvisedEngine(brief, advise(brief.public, zig_band), CONFIG)
    action = engine.open()
    assert action.offer.unit_price == engine.strategy.opening_price()
    assert action.reason == "opening"
