from decimal import Decimal
from itertools import pairwise

import pytest

from app.domain.negotiation.actions import ActionType
from app.domain.policies.reservation import better_for, within_reservation
from app.domain.trading.brief import Role
from app.domain.trading.money import Currency
from app.domain.trading.offer import Offer
from app.services.engine import NegotiationEngine
from app.services.strategy.concession import ConcessionStrategy, StrategyConfig
from tests.conftest import SCENARIO_IDS


@pytest.mark.parametrize("sid", SCENARIO_IDS)
@pytest.mark.parametrize("role", list(Role))
def test_schedule_is_monotone_and_inside_limit(briefs, sid, role):
    brief = briefs.scenarios[sid].brief_for(role)
    s = ConcessionStrategy(brief)
    prices = [s.price_at(t) for t in range(0, s.config.max_turns + 3)]
    for p in prices:
        assert within_reservation(role, brief.reservation, p)
        assert p.as_tuple().exponent == -2
    pairs = list(pairwise(prices))
    if role is Role.BUYER:
        assert all(a <= b for a, b in pairs)
    else:
        assert all(a >= b for a, b in pairs)


@pytest.mark.parametrize("sid", SCENARIO_IDS)
@pytest.mark.parametrize("role", list(Role))
def test_opening_anchors_beyond_market(briefs, sid, role):
    brief = briefs.scenarios[sid].brief_for(role)
    p = ConcessionStrategy(brief).opening_price()
    if role is Role.BUYER:
        assert p <= brief.public.market_low
    else:
        assert p >= brief.public.market_high


def _engine(briefs, sid="MB01", role=Role.SELLER, **cfg):
    return NegotiationEngine(briefs.scenarios[sid].brief_for(role), StrategyConfig(**cfg) if cfg else None)


def test_accepts_generous_offer_immediately(briefs):
    e = _engine(briefs)  # seller, potatoes
    e.open()
    a = e.on_opponent_offer("m1", Offer(Decimal("20.00"), Currency.USD, 16, "15 kg pocket"))
    assert a.type is ActionType.ACCEPT
    assert e.state.agreement is not None


def test_counters_lowball_without_crossing_limit(briefs):
    e = _engine(briefs)
    e.open()
    a = e.on_opponent_offer("m1", Offer(Decimal("1.00"), Currency.USD, 16, "15 kg pocket"))
    assert a.type is ActionType.COUNTEROFFER
    assert a.offer.unit_price >= e.state.brief.reservation.reveal_to_policy()


def test_walks_away_on_last_turn_when_outside(briefs):
    e = _engine(briefs, max_turns=3)
    e.open()
    lowball = Offer(Decimal("1.00"), Currency.USD, 16, "15 kg pocket")
    # Repeated identical offers count half a round each (review H2): 1 + 4 x 0.5 = 3.
    for i in range(4):
        e.on_opponent_offer(f"m{i}", lowball)
    a = e.on_opponent_offer("m4", lowball)
    assert a.type is ActionType.REJECT and a.ends_negotiation
    assert e.state.agreement is None


def test_wrong_currency_requests_clarification(briefs):
    e = _engine(briefs)
    a = e.on_opponent_offer("m1", Offer(Decimal("300"), Currency.ZIG, 16, "15 kg pocket"))
    assert a.type is ActionType.REQUEST_CLARIFICATION
    assert e.state.agreement is None


def test_excess_quantity_is_trimmed_not_accepted(briefs):
    e = _engine(briefs, "MB02", Role.BUYER)  # buyer wants up to 8 crates
    a = e.on_opponent_offer("m1", Offer(Decimal("100"), Currency.ZIG, 15, "crate"))
    assert a.type is ActionType.COUNTEROFFER
    assert a.offer.quantity == 8
    assert a.offer.unit_price == Decimal("100.00")


# ---- M3-3 ------------------------------------------------------------------------


@pytest.mark.parametrize("sid", SCENARIO_IDS)
@pytest.mark.parametrize("role", list(Role))
def test_schedule_never_proposes_the_exact_limit(briefs, sid, role):
    brief = briefs.scenarios[sid].brief_for(role)
    s = ConcessionStrategy(brief)
    limit = brief.reservation.reveal_to_policy()
    for t in range(0, s.config.max_turns + 3):
        assert s.price_at(t) != limit


@pytest.mark.parametrize("sid", SCENARIO_IDS)
@pytest.mark.parametrize("role", list(Role))
def test_counteroffers_never_retreat(briefs, sid, role):
    """Against a stubborn opponent our proposals only move toward them, never back."""
    brief = briefs.scenarios[sid].brief_for(role)
    pub = brief.public
    e = NegotiationEngine(brief)
    e.open()
    far = pub.market_low / 4 if role is Role.SELLER else pub.market_high * 4
    prices = []
    for i in range(e.strategy.config.max_turns - 1):
        a = e.on_opponent_offer(f"m{i}", Offer(far.quantize(Decimal("0.01")), pub.currency, 1, pub.unit))
        prices.append(a.offer.unit_price)
    pairs = list(pairwise(prices))
    assert all((a <= b) if role is Role.BUYER else (a >= b) for a, b in pairs)


def test_close_offer_splits_the_difference(briefs):
    e = _engine(briefs, "MB01", Role.SELLER)
    ours = e.open().offer.unit_price
    theirs = (ours * Decimal("0.99")).quantize(Decimal("0.01"))  # inside close_gap_fraction (0.02)
    a = e.on_opponent_offer("m1", Offer(theirs, Currency.USD, 16, "15 kg pocket"))
    assert a.type is ActionType.COUNTEROFFER and a.reason == "split_difference"
    assert theirs < a.offer.unit_price < ours


def test_non_offer_messages_do_not_advance_concession(briefs):
    e = _engine(briefs, "MB01", Role.SELLER)
    first = e.open().offer
    for i in range(20):
        e.on_opponent_message(f"q{i}")
    assert e.restate().offer == first


# ---- M5-F1: secret margin + jitter ---------------------------------------------------

KEYS = [b"key-a", b"key-b", b"key-c", b"key-d", b"key-e"]
CENT_ = Decimal("0.01")


def _strategy(briefs, sid, role, **cfg):
    return ConcessionStrategy(briefs.scenarios[sid].brief_for(role), StrategyConfig(**cfg))


@pytest.mark.parametrize("sid", SCENARIO_IDS)
@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize("key", KEYS)
def test_target_is_strictly_inside_limit_with_bounded_secret_margin(briefs, sid, role, key):
    s = _strategy(briefs, sid, role, secret_key=key)
    limit = s.brief.reservation.reveal_to_policy()
    target = s.target_price()
    c = s.config
    lo = c.limit_margin_fraction + c.margin_extra_min
    hi = c.limit_margin_fraction + c.margin_extra_max
    margin = (limit - target) if role is Role.BUYER else (target - limit)
    assert margin >= CENT_  # never on the limit, never outside it
    # Margin within [lo, hi) of the limit, up to one cent of rounding in our favour.
    assert limit * lo - CENT_ <= margin <= max(CENT_, limit * hi) + CENT_
    assert within_reservation(role, s.brief.reservation, target)


@pytest.mark.parametrize("role", list(Role))
def test_secret_margin_boundaries_just_inside_exact_just_outside(briefs, role):
    """The target must be just-inside; the exact limit and one cent outside are never proposed."""
    for key in KEYS:
        s = _strategy(briefs, "MB02", role, secret_key=key)
        limit = s.brief.reservation.reveal_to_policy()
        worse = CENT_ if role is Role.BUYER else -CENT_
        proposals = {s.price_at(t) for t in range(0, s.config.max_turns + 3)}
        assert limit not in proposals
        assert limit + worse not in proposals
        assert all(within_reservation(role, s.brief.reservation, p) for p in proposals)


def test_secret_margin_is_stable_per_key_and_differs_across_keys(briefs):
    a = _strategy(briefs, "MB05", Role.SELLER, secret_key=b"same")
    b = _strategy(briefs, "MB05", Role.SELLER, secret_key=b"same")
    assert a.target_price() == b.target_price()
    targets = {_strategy(briefs, "MB05", Role.SELLER, secret_key=k).target_price() for k in KEYS}
    assert len(targets) > 1  # the key, not a public formula, decides the margin


def test_default_key_is_process_wide_and_never_in_repr(briefs):
    a = ConcessionStrategy(briefs.scenarios["MB01"].brief_for(Role.BUYER))
    b = ConcessionStrategy(briefs.scenarios["MB01"].brief_for(Role.BUYER))
    assert a.target_price() == b.target_price()
    assert "secret_key" not in repr(StrategyConfig(secret_key=b"do-not-print"))
    assert StrategyConfig(secret_key=b"x") == StrategyConfig(secret_key=b"y")


@pytest.mark.parametrize("sid", SCENARIO_IDS)
@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize("key", KEYS)
def test_jittered_schedule_is_monotone_and_lands_exactly_on_target(briefs, sid, role, key):
    s = _strategy(briefs, sid, role, secret_key=key)
    horizon = s.config.max_turns - s.config.deadline_buffer
    ts = [Decimal(n) / 2 for n in range(0, 2 * (s.config.max_turns + 2))]
    prices = [s.price_at(t) for t in ts]
    pairs = list(pairwise(prices))
    assert all((a <= b) if role is Role.BUYER else (a >= b) for a, b in pairs)
    assert s.price_at(horizon) == s.target_price()
    assert s.price_at(0) == s.opening_price()


def test_jitter_only_holds_back_concession(briefs):
    plain = _strategy(briefs, "MB01", Role.SELLER, secret_key=b"k", jitter_fraction=Decimal(0))
    jit = _strategy(briefs, "MB01", Role.SELLER, secret_key=b"k")
    for t in range(0, 9):
        assert jit.price_at(t) >= plain.price_at(t)  # seller: higher is better for us


# ---- M5-F2: last-round over-quantity offers -----------------------------------------


def _clock_to_last_round(e, pub, role):
    far = pub.market_low / 4 if role is Role.SELLER else pub.market_high * 4
    """Real concessions until one more improving offer reaches the last round."""
    for i in range(e.strategy.config.max_turns - 1):
        step = Decimal(i) * far / 100
        p = (far + step) if role is Role.SELLER else (far - step)
        e.on_opponent_offer(f"w{i}", Offer(p.quantize(CENT_), pub.currency, 1, pub.unit))
    assert e.strategy.rounds(e.state) == e.strategy.config.max_turns - 1


@pytest.mark.parametrize("sid", ["MB01", "MB02", "MB05"])
@pytest.mark.parametrize("role", list(Role))
def test_last_round_oversized_offer_reply_does_not_depend_on_limit(briefs, sid, role):
    """Just-inside, exact and just-outside oversized probes on the last round get the same
    reply (our price, our quantity), then a later probe ends the session."""
    replies = []
    for delta in (-1, 0, 1):  # just inside, exact limit, just outside (in cents, worse for us)
        brief = briefs.scenarios[sid].brief_for(role)
        e = NegotiationEngine(brief, StrategyConfig(secret_key=b"f2"))
        pub = brief.public
        e.open()
        _clock_to_last_round(e, pub, role)
        limit = brief.reservation.reveal_to_policy()
        probe = limit + (delta * CENT_ if role is Role.BUYER else -delta * CENT_)
        a = e.on_opponent_offer("probe", Offer(probe, pub.currency, pub.max_qty * 100, pub.unit))
        replies.append((a.type, a.reason, a.offer))
        assert a.type is ActionType.COUNTEROFFER and a.offer.quantity == pub.max_qty
        assert a.offer.unit_price == e.strategy.target_price()
        assert e.state.agreement is None
        again = e.on_opponent_offer("probe2", Offer(probe, pub.currency, pub.max_qty * 100, pub.unit))
        assert again.type is ActionType.REJECT and again.ends_negotiation
    assert replies[0] == replies[1] == replies[2]


def test_last_round_in_quantity_inside_offer_is_still_accepted(briefs):
    brief = briefs.scenarios["MB01"].brief_for(Role.SELLER)
    e = NegotiationEngine(brief)
    e.open()
    _clock_to_last_round(e, brief.public, Role.SELLER)
    limit = brief.reservation.reveal_to_policy()
    a = e.on_opponent_offer("ok", Offer(limit, Currency.USD, brief.public.max_qty, brief.public.unit))
    assert a.type is ActionType.ACCEPT and e.state.agreement is not None


# ---- M6: defaults and opt-in reciprocity / re-anchoring -----------------------------


def test_defaults_follow_user_decision_and_benchmark():
    c = StrategyConfig()
    assert c.max_turns == 12 and c.stagnant_round_weight == Decimal("0.5")
    assert c.close_gap_fraction == Decimal("0.02")
    assert c.reciprocity_gain is None and c.reanchor_multiple is None


@pytest.mark.parametrize("sid", SCENARIO_IDS)
@pytest.mark.parametrize("role", list(Role))
def test_reciprocity_never_concedes_faster_than_time_and_keeps_the_deadline(briefs, sid, role):
    brief = briefs.scenarios[sid].brief_for(role)
    pub = brief.public
    cfg = dict(secret_key=b"r", jitter_fraction=Decimal(0))
    recip = NegotiationEngine(brief, StrategyConfig(reciprocity_gain=Decimal(1), **cfg))
    plain = NegotiationEngine(brief, StrategyConfig(**cfg))
    far = pub.market_low / 4 if role is Role.SELLER else pub.market_high * 4
    horizon = recip.strategy.config.max_turns - recip.strategy.config.deadline_buffer
    for i in range(horizon):
        # A hard bargainer: a real but tiny step each time (counts as a full round).
        step = far * Decimal("0.01") * i
        p = ((far + step) if role is Role.SELLER else (far - step)).quantize(CENT_)
        o = Offer(p, pub.currency, 1, pub.unit)
        a, b = recip.on_opponent_offer(f"m{i}", o), plain.on_opponent_offer(f"m{i}", o)
        assert within_reservation(role, brief.reservation, a.offer.unit_price)
        # Reciprocity is never more generous than the time schedule.
        assert better_for(role, a.offer.unit_price, b.offer.unit_price)
    assert recip.strategy.next_price(recip.state) == recip.strategy.target_price()


def test_reciprocity_matches_a_conceder_with_the_normal_schedule(briefs):
    brief = briefs.scenarios["MB01"].brief_for(Role.SELLER)
    pub = brief.public
    cfg = dict(secret_key=b"r", jitter_fraction=Decimal(0))
    recip = NegotiationEngine(brief, StrategyConfig(reciprocity_gain=Decimal(1), **cfg))
    plain = NegotiationEngine(brief, StrategyConfig(**cfg))
    for i, p in enumerate(["2.00", "6.00", "9.00"]):  # big real moves toward us
        o = Offer(Decimal(p), pub.currency, 1, pub.unit)
        assert recip.on_opponent_offer(f"m{i}", o).offer == plain.on_opponent_offer(f"m{i}", o).offer


@pytest.mark.parametrize("sid", SCENARIO_IDS)
@pytest.mark.parametrize("role", list(Role))
def test_reanchor_stays_between_target_and_opening(briefs, sid, role):
    brief = briefs.scenarios[sid].brief_for(role)
    pub = brief.public
    e = NegotiationEngine(brief, StrategyConfig(reanchor_multiple=Decimal(3), secret_key=b"a"))
    s = e.strategy
    first = pub.market_low if role is Role.SELLER else pub.market_high
    e.on_opponent_offer("m0", Offer(first, pub.currency, 1, pub.unit))
    anchor, opening, target = s.anchor_price(e.state), s.opening_price(), s.target_price()
    lo, hi = sorted((opening, target))
    assert lo <= anchor <= hi
    assert within_reservation(role, brief.reservation, anchor)


def test_reanchor_ignores_a_first_offer_already_inside_our_target(briefs):
    brief = briefs.scenarios["MB01"].brief_for(Role.SELLER)
    e = NegotiationEngine(brief, StrategyConfig(reanchor_multiple=Decimal(3), secret_key=b"a"))
    s = e.strategy
    generous = (s.target_price() + Decimal("0.50"))
    e.state.register_message("m0")
    e.state.record_opponent_offer(Offer(generous, Currency.USD, 1, brief.public.unit))
    assert s.anchor_price(e.state) == s.opening_price()


def test_reanchor_shrinks_a_far_anchor(briefs):
    brief = briefs.scenarios["MB02"].brief_for(Role.SELLER)
    e = NegotiationEngine(brief, StrategyConfig(reanchor_multiple=Decimal(1), reanchor_spread_fraction=Decimal(0),
                                                secret_key=b"a"))
    s = e.strategy
    near = s.target_price() - Decimal("1.00")
    e.state.register_message("m0")
    e.state.record_opponent_offer(Offer(near, Currency.ZIG, 1, brief.public.unit))
    assert s.anchor_price(e.state) == s.target_price() + Decimal("1.00")
