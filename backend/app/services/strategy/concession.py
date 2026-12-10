"""Deterministic strategy: anchored opening + time-based concession, optional reciprocity.

    f_time(t)  = (t / H) ** k            the deadline schedule (H = max_turns - deadline_buffer)
    f_floor(t) = (t / H) ** k_floor      the slowest we ever concede (k_floor > k)
    f(t)       = clamp(gain * their_movement / D, f_floor(t), f_time(t))
    price(t)   = anchor + (target - anchor) * f(t) * (1 - jitter)

``D = |anchor - target|``. We never concede faster than the time schedule, and never slower
than the floor schedule. Both reach the target at ``H``, so the deadline behaviour is the
same as the plain time-based baseline. Between those bounds we match the opponent's own
movement: a hard bargainer gets small steps, a conceder gets the normal schedule (M6 #2).
Reciprocity (M6 #2) and re-anchoring (M6 #4) are EXPERIMENTAL and OFF by default: in the
mock benchmark both lowered the valid agreement rate.

Every price is rounded *toward our own favour*, and both the anchor and the target are
inside the boundary, so the curve can never cross the reservation price.

Limit secrecy (M5-F1). The target sits a *secret* margin inside the limit: a public floor
(``limit_margin_fraction``) plus an extra fraction drawn from a process-wide key generated
with ``secrets``. The extra is derived per brief and role, so it is stable for the life of
the process: many practice sessions on one brief all see the same target, which stops an
attacker from averaging the margin out across sessions. Intermediate prices also get a
small secret jitter in our favour, so the curve cannot be inverted exactly.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from app.domain.negotiation.actions import ActionType, AgentAction
from app.domain.negotiation.state import NegotiationState, OfferRecord, Party
from app.domain.policies.reservation import better_for, within_reservation
from app.domain.trading.brief import AgentBrief, Role
from app.domain.trading.money import CENT
from app.domain.trading.offer import Offer, normalise_unit

# One secret per process (M5-F1). Never logged, printed or persisted.
_PROCESS_KEY = secrets.token_bytes(32)


@dataclass(frozen=True)
class StrategyConfig:
    # ASSUMPTION A-03: the counterpart.s turn limit is unknown; this is our own budget.
    max_turns: int = 12  # user decision 2026-12-07 (was 10)
    anchor_fraction: Decimal = Decimal("0.15")  # of market spread beyond the market edge
    concession_exponent: Decimal = Decimal("3")
    # Reach the boundary this many turns before walking away, so a late-conceding
    # opponent still gets a chance to meet us (found by MB02/MB05 self-play).
    deadline_buffer: int = 2
    # M3-3 / M5-F1: stop conceding a margin short of the limit (min 1 cent), so no
    # proposal sits on the limit. Only a final-round acceptance may reach it. The margin
    # is this public floor PLUS a secret extra in [margin_extra_min, margin_extra_max).
    limit_margin_fraction: Decimal = Decimal("0.01")
    margin_extra_min: Decimal = Decimal("0.005")
    margin_extra_max: Decimal = Decimal("0.025")
    # Secret per-offer jitter: up to this fraction of the scheduled concession is held
    # back (in our favour) before the horizon. Zero at the horizon.
    jitter_fraction: Decimal = Decimal("0.10")
    # When the opponent is inside our limit and within this fraction of our price,
    # split the difference instead of stepping along the schedule.
    close_gap_fraction: Decimal = Decimal("0.02")  # M6 #7: was 0.05
    # Concession clock weights (review H2).
    min_improvement_fraction: Decimal = Decimal("0.0025")
    stagnant_round_weight: Decimal = Decimal("0.5")
    # ---- EXPERIMENTAL: evaluated and rejected, kept OFF.
    # Both lowered the mock benchmark's valid agreement rate. Do not enable without a new evaluation.
    # M6 #2: reciprocity. Our movement = gain x their movement, clamped to the floor and
    # time schedules. ``None`` disables it (pure time schedule). ``1`` = match their movement.
    reciprocity_gain: Decimal | None = None
    reciprocity_floor_exponent: Decimal = Decimal("6")  # only used when reciprocity_gain is set
    # M6 #4: once the opponent's first offer is seen, cap our anchor's distance from
    # the target at ``multiple x their gap to our target + spread_fraction x market spread``.
    # Applies only while their first offer is outside our target. ``None`` disables it
    # (from public data a tight brief looks like a wide one; it cost surplus).
    reanchor_multiple: Decimal | None = None
    reanchor_spread_fraction: Decimal = Decimal("0.25")  # only used when reanchor_multiple is set
    # ---- end EXPERIMENTAL
    # Test/benchmark hook: a fixed key makes the secret margin reproducible. Never logged.
    secret_key: bytes | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.max_turns <= self.deadline_buffer or self.deadline_buffer < 0:
            raise ValueError("max_turns must exceed deadline_buffer")
        if not (Decimal(0) <= self.margin_extra_min <= self.margin_extra_max):
            raise ValueError("need 0 <= margin_extra_min <= margin_extra_max")
        if not (Decimal(0) <= self.jitter_fraction < Decimal(1)):
            raise ValueError("jitter_fraction must be in [0, 1)")


class ConcessionStrategy:
    """Recommends prices and actions for one brief. Policy (state.py) still authorises them."""

    def __init__(self, brief: AgentBrief, config: StrategyConfig | None = None) -> None:
        self.brief = brief
        self.config = config or StrategyConfig()

    @property
    def _role(self) -> Role:
        return self.brief.role

    def _round_ours(self, price: Decimal) -> Decimal:
        rounding = ROUND_FLOOR if self._role is Role.BUYER else ROUND_CEILING
        return price.quantize(CENT, rounding=rounding)

    # ---- secrets (M5-F1) ------------------------------------------------------------

    def _secret_unit(self, label: str) -> Decimal:
        """A deterministic-per-process value in [0, 1), keyed on public brief fields."""
        pub = self.brief.public
        msg = "|".join(
            (
                label,
                pub.scenario_id,
                pub.role.value,
                pub.item,
                pub.unit,
                pub.currency.value,
                str(pub.market_low),
                str(pub.market_high),
                str(pub.max_qty),
            )
        ).encode()
        digest = hmac.new(self.config.secret_key or _PROCESS_KEY, msg, hashlib.sha256).digest()
        return Decimal(int.from_bytes(digest[:8], "big")) / Decimal(2**64)

    def _margin_fraction(self) -> Decimal:
        c = self.config
        extra_range = c.margin_extra_max - c.margin_extra_min
        return c.limit_margin_fraction + c.margin_extra_min + extra_range * self._secret_unit("margin")

    def _jitter(self, t: Decimal) -> Decimal:
        return self.config.jitter_fraction * self._secret_unit(f"jitter:{t.normalize()}")

    # ---- prices ---------------------------------------------------------------------

    def target_price(self) -> Decimal:
        """The furthest the concession schedule goes: a secret margin inside the limit."""
        limit = self.brief.reservation.reveal_to_policy()
        # On small limits the fraction rounds below a cent; a secret 1-4 cent floor keeps the
        # target key-dependent there too (review R5).
        floor = CENT * (1 + int(self._secret_unit("margin-floor") * 4))
        margin = max(floor, limit * self._margin_fraction())
        if self._role is Role.BUYER:
            return max(CENT, self._round_ours(limit - margin))
        return self._round_ours(limit + margin)

    def opening_price(self) -> Decimal:
        """Our anchor: beyond the favourable market edge, never past the target."""
        pub = self.brief.public
        target = self.target_price()
        spread = pub.market_high - pub.market_low
        if self._role is Role.BUYER:
            anchor = pub.market_low - spread * self.config.anchor_fraction
            return self._round_ours(max(CENT, min(anchor, target)))
        anchor = pub.market_high + spread * self.config.anchor_fraction
        return self._round_ours(max(anchor, target))

    def _their_prices(self, state: NegotiationState) -> list[Decimal]:
        cur = self.brief.public.currency
        return [r.offer.unit_price for r in state.opponent_offers() if r.offer.currency is cur]

    def anchor_price(self, state: NegotiationState | None = None) -> Decimal:
        """Opening price, re-anchored once the opponent's first offer is known (M6 #4, EXPERIMENTAL, off by default).

        If their first offer sits ``gap`` beyond our target, our anchor is kept no further
        than ``multiple x gap + spread_fraction x spread`` from the target. So on a tight
        brief we stop crossing empty price space, and on a wide brief (big gap) nothing
        changes. Uses only the target the schedule already converges to (no new limit use).
        """
        opening = self.opening_price()
        mult = self.config.reanchor_multiple
        theirs = self._their_prices(state) if state is not None else []
        if mult is None or not theirs:
            return opening
        target, first = self.target_price(), theirs[0]
        gap = (target - first) if self._role is Role.SELLER else (first - target)
        if gap <= 0:
            return opening  # their first offer is already at or inside our target
        pub = self.brief.public
        cap = mult * gap + self.config.reanchor_spread_fraction * (pub.market_high - pub.market_low)
        if self._role is Role.SELLER:
            return self._round_ours(max(target, min(opening, target + cap)))
        return self._round_ours(max(CENT, min(target, max(opening, target - cap))))

    def _their_movement(self, state: NegotiationState) -> Decimal:
        """How far the opponent has moved toward us: first offer to their best offer."""
        theirs = self._their_prices(state)
        if len(theirs) < 2:
            return Decimal(0)
        best = theirs[0]
        for p in theirs[1:]:
            if better_for(self._role, p, best):
                best = p
        return abs(best - theirs[0])

    def _clock(self, records: list[OfferRecord]) -> Decimal:
        clock, best = Decimal(0), None
        for rec in records:
            p = rec.offer.unit_price
            if best is None:
                clock += 1
            else:
                step = max(CENT, best * self.config.min_improvement_fraction)
                improved = (p - best >= step) if self._role is Role.SELLER else (best - p >= step)
                clock += 1 if improved else self.config.stagnant_round_weight
            if best is None or better_for(self._role, p, best):
                best = p
        return clock

    def rounds(self, state: NegotiationState) -> Decimal:
        """Concession clock, driven by opponent *offers* (never raw messages).

        An offer that improves on their previous best by a real step counts 1. A
        repeated or worse offer counts only ``stagnant_round_weight`` (review H2), so
        repeating one number cannot cheaply run down our schedule.
        """
        return self._clock(state.opponent_offers())

    def next_price(self, state: NegotiationState) -> Decimal:
        """Scheduled price, never retreating from a concession we already made."""
        price = self.price_at(self.rounds(state), state)
        prev = state.outstanding(Party.AGENT) or (state.agent_offers()[-1] if state.agent_offers() else None)
        if prev is not None and prev.offer.currency is self.brief.public.currency:
            p = prev.offer.unit_price
            price = max(price, p) if self._role is Role.BUYER else min(price, p)
        return price

    def price_at(self, turn: int | Decimal, state: NegotiationState | None = None) -> Decimal:
        """Scheduled price at clock value ``turn``. Without ``state``: the time schedule only."""
        c = self.config
        anchor = self.anchor_price(state)
        target = self.target_price()
        horizon = Decimal(c.max_turns - c.deadline_buffer)
        t = min(max(Decimal(turn), Decimal(0)), horizon)
        tau = t / horizon
        frac = tau**c.concession_exponent
        if state is not None and c.reciprocity_gain is not None and anchor != target:
            floor = tau**c.reciprocity_floor_exponent
            matched = c.reciprocity_gain * self._their_movement(state) / abs(anchor - target)
            frac = min(frac, max(floor, matched))
        if t < horizon:
            frac *= 1 - self._jitter(t)
        return self._round_ours(anchor + (target - anchor) * frac)

    def opening_offer(self) -> Offer:
        """Opening price for our full maximum quantity."""
        pub = self.brief.public
        return Offer(self.opening_price(), pub.currency, pub.max_qty, pub.unit)

    def decide(self, state: NegotiationState, opp: OfferRecord) -> AgentAction:
        """Recommend accept, counter, clarify or walk away for the opponent's offer ``opp``."""
        pub = self.brief.public
        o = opp.offer
        if o.currency is not pub.currency:
            return AgentAction(ActionType.REQUEST_CLARIFICATION, reason="currency_mismatch")
        if normalise_unit(o.unit) != normalise_unit(pub.unit):
            return AgentAction(ActionType.REQUEST_CLARIFICATION, reason="unit_mismatch")

        role, t = self._role, self.rounds(state)
        qty = min(o.quantity, pub.max_qty)
        ours = self.next_price(state)
        inside = within_reservation(role, self.brief.reservation, o.unit_price)
        qty_ok = o.quantity <= pub.max_qty
        last_turn = t >= self.config.max_turns
        theirs_better = better_for(role, o.unit_price, ours)  # implies inside: ours is inside

        if not theirs_better and not last_turn:
            gap = abs(ours - o.unit_price)
            # Decided on the gap alone (review H3): branching the *reply type* on whether
            # their offer is inside our limit would let them binary-search the limit.
            if gap <= ours * self.config.close_gap_fraction:
                mid = self._round_ours((ours + o.unit_price) / 2)
                target = self.target_price()
                mid = max(mid, target) if role is Role.SELLER else min(mid, target)  # never past our target
                if mid == o.unit_price and inside and qty_ok:
                    return AgentAction(ActionType.ACCEPT, offer=o, accept_offer_id=opp.offer_id, reason="close_enough")
                return AgentAction(
                    ActionType.COUNTEROFFER, offer=Offer(mid, pub.currency, qty, pub.unit), reason="split_difference"
                )

        if inside and qty_ok and (theirs_better or last_turn):
            return AgentAction(ActionType.ACCEPT, offer=o, accept_offer_id=opp.offer_id, reason="acceptable")
        if theirs_better:
            # Their price is at least as good as ours (so inside); too many units: keep it, fix qty.
            return AgentAction(
                ActionType.COUNTEROFFER, offer=Offer(o.unit_price, pub.currency, qty, pub.unit), reason="fix_quantity"
            )
        if last_turn:
            # M5-F2: an over-quantity offer on the first last-round message gets OUR price with
            # our quantity, whether it is inside or outside the limit. Walk on any later one.
            # Nothing here depends on ``inside``; only the binding ACCEPT above does.
            if not qty_ok and self._clock(state.opponent_offers()[:-1]) < self.config.max_turns:
                return AgentAction(
                    ActionType.COUNTEROFFER,
                    offer=Offer(ours, pub.currency, qty, pub.unit),
                    reason="concede_on_schedule",
                )
            return AgentAction(ActionType.REJECT, ends_negotiation=True, reason="no_acceptable_deal")
        return AgentAction(
            ActionType.COUNTEROFFER, offer=Offer(ours, pub.currency, qty, pub.unit), reason="concede_on_schedule"
        )
