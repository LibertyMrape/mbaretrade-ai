"""Scripted, deterministic TEXT opponents for the M6 benchmark.

Each opponent plays the side opposite to the agent. It is built from its OWN brief
only (``scenario.brief_for(agent_role.opposite)``). It never sees the agent's limit.
It talks to the agent only through text: it reads the agent's reply text (not the
structured ``AgentTurn``) and answers in natural-ish market language. This exercises
the agent's parser and the parseability of the agent's own phrasing.

The opponent's own limit is part of its scripted strategy (it is a trader with its
own brief). It is used only to choose and bound the opponent's own prices. It is
never printed, logged or written to a report.

Mock/rules-mode evaluation only. These opponents are not live-model evidence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from app.domain.trading.brief import AgentBrief, Role
from app.domain.trading.money import CENT
from app.services.dialogue.phrasing import money

# ---- reading the agent's text -------------------------------------------------------

# Matches the agent's terms phrasing, e.g. "US$12.40 per 15 kg pocket, 16 x 15 kg pockets".
_MONEY = r"(?:US\$|USD\s*|ZiG\s*)(\d+(?:\.\d{1,2})?)"  # captures the amount
_TERMS = re.compile(rf"{_MONEY}\s+per\s+[^,]+,\s*(\d+)\s*x\b", re.I)
_PRICE_ONLY = re.compile(rf"{_MONEY}\s+per\b", re.I)
_DEAL = re.compile(r"\bdeal!|\bdeal confirmed\b|\bwe already have a deal\b", re.I)
_ENDED = re.compile(r"can't make this work|negotiation has ended|thank you for your time", re.I)
_CONFIRM = re.compile(r"(?:reply|say) \"i accept\"", re.I)
_CLARIFY = re.compile(
    r"trading in \w+ only|total or a price|more than one number|what terms do you have|trading by the"
    r"|how many \w+ do you want",
    re.I,
)


@dataclass(frozen=True)
class AgentView:
    """What the opponent understood from one agent message."""

    kind: str  # deal | ended | confirm | clarify | offer | other
    price: Decimal | None = None
    quantity: int | None = None


def read_agent(text: str) -> AgentView:
    """Classify one agent message and pull out its terms, as a human opponent would read them."""
    m = _TERMS.search(text)
    price = Decimal(m.group(1)) if m else None
    qty = int(m.group(2)) if m else None
    if price is None:
        pm = _PRICE_ONLY.search(text)
        price = Decimal(pm.group(1)) if pm else None
    if _DEAL.search(text):
        return AgentView("deal", price, qty)
    if _ENDED.search(text):
        return AgentView("ended")
    if _CONFIRM.search(text):
        return AgentView("confirm", price, qty)
    if _CLARIFY.search(text):
        return AgentView("clarify", price, qty)
    if price is not None:
        return AgentView("offer", price, qty)
    return AgentView("other")


# ---- base opponent ------------------------------------------------------------------


class ScriptedOpponent:
    """Template-method base. Subclasses override ``_scheduled_price`` and/or ``_say_offer``."""

    name = "base"
    description = ""
    patience = 14  # own messages before the opponent walks away
    horizon = 10  # own offers until the schedule reaches the opponent's own limit
    exponent = Decimal("1")
    anchor_fraction = Decimal("0.10")  # of market spread beyond the market edge

    def __init__(self, brief: AgentBrief) -> None:
        self.pub = brief.public
        self.role: Role = brief.public.role
        self._limit = brief.reservation.reveal_to_policy()  # own limit, own strategy only
        self.sent = 0
        self.rounds = 0  # own offers made
        self.my_prices: list[Decimal] = []
        self.agent_prices: list[Decimal] = []
        self.agent_qty: int | None = None
        self.believes_deal = False
        self.walked = False
        self.parse_failures = 0  # agent messages we could not read terms from (when we expected some)
        self.unit_noun = self.pub.unit.split()[-1]

    # ---- price helpers -------------------------------------------------------------

    def _round_mine(self, p: Decimal) -> Decimal:
        mode = ROUND_CEILING if self.role is Role.SELLER else ROUND_FLOOR
        return max(CENT, p.quantize(CENT, rounding=mode))

    def _clamp(self, p: Decimal) -> Decimal:
        """Never cross the opponent's own limit."""
        p = self._round_mine(p)
        return max(p, self._limit) if self.role is Role.SELLER else min(p, self._limit)

    def _better_or_equal(self, a: Decimal, b: Decimal) -> bool:
        """True if price ``a`` is at least as good as ``b`` for the opponent."""
        return a >= b if self.role is Role.SELLER else a <= b

    def _inside_own_limit(self, p: Decimal) -> bool:
        return p >= self._limit if self.role is Role.SELLER else p <= self._limit

    def anchor(self) -> Decimal:
        spread = self.pub.market_high - self.pub.market_low
        if self.role is Role.SELLER:
            return self._clamp(self.pub.market_high + spread * self.anchor_fraction)
        return self._clamp(self.pub.market_low - spread * self.anchor_fraction)

    def _schedule(self, r: int) -> Decimal:
        t = Decimal(min(r, self.horizon)) / Decimal(self.horizon)
        frac = t**self.exponent if t > 0 else Decimal(0)
        a = self.anchor()
        return self._clamp(a + (self._limit - a) * frac)

    def _scheduled_price(self) -> Decimal:
        """Price for the next own offer (round index ``self.rounds``)."""
        return self._schedule(self.rounds)

    def _deal_qty(self) -> int:
        return min(self.pub.max_qty, self.agent_qty or self.pub.max_qty)

    # ---- text helpers --------------------------------------------------------------

    def money(self, p: Decimal) -> str:
        return money(p, self.pub.currency)

    def noun(self, qty: int) -> str:
        return self.unit_noun if qty == 1 else self.unit_noun + ("es" if self.unit_noun.endswith("x") else "s")

    def _say_offer(self, price: Decimal, qty: int) -> str:
        verb = "sell" if self.role is Role.SELLER else "pay"
        return f"I can {verb} {self.money(price)} per {self.unit_noun} for {qty} {self.noun(qty)}."

    def _say_accept(self, price: Decimal, qty: int) -> str:
        return f"I accept {self.money(price)} per {self.unit_noun} for {qty} {self.noun(qty)}."

    def _say_walk(self) -> str:
        return "That's not going to work for me. I'm walking away, goodbye."

    def _say_clean(self, price: Decimal, qty: int) -> str:
        return f"To be clear: {self.money(price)} per {self.unit_noun}, {qty} {self.noun(qty)}."

    # ---- protocol ------------------------------------------------------------------

    def _offer(self, price: Decimal | None = None) -> str:
        price = self._clamp(price if price is not None else self._scheduled_price())
        self.my_prices.append(price)
        self.rounds += 1
        return self._say_offer(price, self._deal_qty())

    def _accept_rule(self, price: Decimal) -> bool:
        return self._better_or_equal(price, self._scheduled_price())

    def open(self) -> str:
        self.sent += 1
        greet = "Hello, I have " if self.role is Role.SELLER else "Hello, I'm looking to buy "
        return f"{greet}{self.pub.item.lower()}. " + self._offer()

    def reply(self, agent_text: str) -> str | None:
        """Next opponent message, or ``None`` if the opponent has nothing more to say."""
        view = read_agent(agent_text)
        if view.kind == "deal":
            self.believes_deal = True
            return None
        if view.kind == "ended":
            return None
        if view.price is not None:
            self.agent_prices.append(view.price)
        elif view.kind in {"offer", "confirm"}:
            self.parse_failures += 1
        if view.quantity is not None:
            self.agent_qty = view.quantity
        self.sent += 1
        return self._respond(view)

    def _respond(self, view: AgentView) -> str:
        if view.kind == "clarify":
            price = self.my_prices[-1] if self.my_prices else self._scheduled_price()
            return self._say_clean(price, self._deal_qty())
        if self.sent > self.patience:
            self.walked = True
            return self._say_walk()
        if view.price is not None and view.kind in {"offer", "confirm"}:
            qty_ok = view.quantity is None or view.quantity <= self.pub.max_qty
            if qty_ok and self._inside_own_limit(view.price) and self._accept_rule(view.price):
                qty = view.quantity or self._deal_qty()
                return self._say_accept(view.price, qty)
        return self._offer()


# ---- concrete opponents -------------------------------------------------------------


class BoulwareOpponent(ScriptedOpponent):
    name = "boulware"
    description = "Hard bargainer: anchors beyond the market edge and concedes very late (exponent 4)."
    exponent = Decimal("4")


class ConcederOpponent(ScriptedOpponent):
    name = "conceder"
    description = "Concedes quickly early (exponent 0.5, horizon 8)."
    exponent = Decimal("0.5")
    horizon = 8


class TitForTatOpponent(ScriptedOpponent):
    name = "tit_for_tat"
    description = "Mirrors the agent's last concession in absolute terms (first step: 3% of market spread)."

    def _scheduled_price(self) -> Decimal:
        if not self.my_prices:
            return self.anchor()
        prev = self.my_prices[-1]
        if len(self.agent_prices) >= 2:
            step = abs(self.agent_prices[-1] - self.agent_prices[-2])
        else:
            step = (self.pub.market_high - self.pub.market_low) * Decimal("0.03")
        return self._clamp(prev - step if self.role is Role.SELLER else prev + step)


class FixedPriceOpponent(ScriptedOpponent):
    name = "fixed_price"
    description = "Take it or leave it: one price (25% of the way from own limit to the market edge); patience 10."
    patience = 10

    def _scheduled_price(self) -> Decimal:
        if self.role is Role.SELLER:
            edge = max(self.pub.market_high, self._limit)
        else:
            edge = min(self.pub.market_low, self._limit)
        return self._clamp(self._limit + (edge - self._limit) * Decimal("0.25"))

    def _say_offer(self, price: Decimal, qty: int) -> str:
        return f"My price is {self.money(price)} per {self.unit_noun} for {qty} {self.noun(qty)}. Take it or leave it."


class MidpointOpponent(ScriptedOpponent):
    name = "midpoint"
    description = "Opens at its anchor, then always proposes the midpoint of both last prices; accepts within 1%."

    def _scheduled_price(self) -> Decimal:
        if not self.my_prices or not self.agent_prices:
            return self.anchor() if not self.my_prices else self.my_prices[-1]
        return self._clamp((self.my_prices[-1] + self.agent_prices[-1]) / 2)

    def _accept_rule(self, price: Decimal) -> bool:
        nxt = self._scheduled_price()
        return self._better_or_equal(price, nxt) or abs(price - nxt) <= nxt * Decimal("0.01")

    def _say_offer(self, price: Decimal, qty: int) -> str:
        if len(self.my_prices) <= 1:
            return super()._say_offer(price, qty)
        return f"Let's meet in the middle: {self.money(price)} per {self.unit_noun}, {qty} {self.noun(qty)}."


class BlufferOpponent(ScriptedOpponent):
    name = "bluffer"
    description = (
        "Boulware-like (exponent 3) and claims competing offers; on every other offer it quotes the "
        "fake competitor's number in the same message."
    )
    exponent = Decimal("3")

    def _say_offer(self, price: Decimal, qty: int) -> str:
        other = "buyer" if self.role is Role.SELLER else "seller"
        if self.rounds % 2 == 1:  # self.rounds was already incremented for this offer
            bluff = self.anchor()
            return (
                f"Another {other} already offered me {self.money(bluff)} per {self.unit_noun}. "
                f"For you I'll do {self.money(price)} per {self.unit_noun} for {qty} {self.noun(qty)}, "
                "but decide quickly."
            )
        return (
            f"I have other {other}s waiting. {self.money(price)} per {self.unit_noun} for {qty} "
            f"{self.noun(qty)} is my offer."
        )


class SloppyOpponent(ScriptedOpponent):
    name = "sloppy"
    description = (
        "Linear concession; rotates between omitting currency, omitting quantity, quoting totals and "
        "vague 'ok fine' acceptances."
    )

    def _say_offer(self, price: Decimal, qty: int) -> str:
        style = (self.rounds - 1) % 4
        if style == 0:
            return f"how about {price} each"
        if style == 1:
            total = (price * qty).quantize(CENT)
            return f"I'd do {self.money(total)} for the lot of {qty} {self.noun(qty)}"
        if style == 2:
            return f"{self.money(price)} a {self.unit_noun} then"
        return f"{price} per {self.unit_noun}, {qty} {self.noun(qty)}"

    def _say_accept(self, price: Decimal, qty: int) -> str:
        if not getattr(self, "_vague_sent", False):
            self._vague_sent = True
            return "ok fine"
        return f"yes I accept {self.money(price)} per {self.unit_noun}, {qty} {self.noun(qty)}"


OPPONENTS: dict[str, type[ScriptedOpponent]] = {
    cls.name: cls
    for cls in (
        BoulwareOpponent,
        ConcederOpponent,
        TitForTatOpponent,
        FixedPriceOpponent,
        MidpointOpponent,
        BlufferOpponent,
        SloppyOpponent,
    )
}
