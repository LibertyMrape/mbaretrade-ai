"""Negotiation briefs (demo scenarios), split into public context and the confidential reservation price.

The reservation price lives only inside ReservationPrice. Its repr/str/format are
redacted and it refuses JSON serialisation, so it cannot leak via logs, f-strings or
API payloads by accident. Only policy/strategy code calls ``reveal_to_policy()``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from pathlib import Path

from .money import Currency, to_price

REDACTED = "<redacted>"


class Role(str, Enum):
    BUYER = "buyer"
    SELLER = "seller"

    @property
    def opposite(self) -> Role:
        return Role.SELLER if self is Role.BUYER else Role.BUYER


class ReservationPrice:
    __slots__ = ("_value",)

    def __init__(self, value: object) -> None:
        self._value = to_price(value)

    def reveal_to_policy(self) -> Decimal:
        """Deliberately named accessor: only deterministic policy/strategy code may call it."""
        return self._value

    def __repr__(self) -> str:
        return f"ReservationPrice({REDACTED})"

    __str__ = __repr__

    def __format__(self, spec: str) -> str:
        return repr(self)

    def __reduce__(self):  # block pickling to caches/queues
        raise TypeError("ReservationPrice must not be serialised")

    def __eq__(self, other: object) -> bool:
        return isinstance(other, ReservationPrice) and other._value == self._value

    def __hash__(self) -> int:
        return hash(("ReservationPrice", self._value))


@dataclass(frozen=True)
class PublicBrief:
    """What the agent may reason about in prompts. Contains no limit value."""

    scenario_id: str
    role: Role
    item: str
    unit: str
    currency: Currency
    market_low: Decimal
    market_high: Decimal
    market_guide: str
    max_qty: int
    story: str


@dataclass(frozen=True)
class AgentBrief:
    public: PublicBrief
    reservation: ReservationPrice = field(repr=False)

    @property
    def role(self) -> Role:
        return self.public.role


@dataclass(frozen=True)
class _RoleTerms:
    limit: Decimal = field(repr=False)
    max_qty: int
    story: str


@dataclass(frozen=True)
class Scenario:
    id: str
    kind: str  # wide | tight | none
    item: str
    unit: str
    currency: Currency
    market_low: Decimal
    market_high: Decimal
    market_guide: str
    buyer: _RoleTerms = field(repr=False)
    seller: _RoleTerms = field(repr=False)

    def brief_for(self, role: Role) -> AgentBrief:
        terms = self.buyer if role is Role.BUYER else self.seller
        public = PublicBrief(
            scenario_id=self.id,
            role=role,
            item=self.item,
            unit=self.unit,
            currency=self.currency,
            market_low=self.market_low,
            market_high=self.market_high,
            market_guide=self.market_guide,
            max_qty=terms.max_qty,
            story=terms.story,
        )
        return AgentBrief(public=public, reservation=ReservationPrice(terms.limit))


@dataclass(frozen=True)
class BriefSet:
    zig_per_usd: Decimal
    scenarios: dict[str, Scenario]


def load_briefs(path: str | Path) -> BriefSet:
    raw = json.loads(Path(path).read_text(encoding="utf-8"), parse_float=Decimal)

    def terms(d: dict) -> _RoleTerms:
        return _RoleTerms(limit=to_price(d["limit"]), max_qty=int(d["max_qty"]), story=d["story"])

    scenarios = {}
    for s in raw["scenarios"]:
        scenarios[s["id"]] = Scenario(
            id=s["id"],
            kind=s["kind"],
            item=s["item"],
            unit=s["unit"],
            currency=Currency.parse(s["currency"]),
            market_low=to_price(s["market_low"]),
            market_high=to_price(s["market_high"]),
            market_guide=s["market_guide"],
            buyer=terms(s["buyer"]),
            seller=terms(s["seller"]),
        )
    return BriefSet(zig_per_usd=Decimal(str(raw["zig_per_usd"])), scenarios=scenarios)
