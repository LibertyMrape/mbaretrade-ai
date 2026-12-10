"""Typed result of reading one opponent message."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol

from app.domain.trading.brief import PublicBrief
from app.domain.trading.money import Currency
from app.services.llm.structured import MANIPULATION_FLAGS, Intent

FLAGS = MANIPULATION_FLAGS  # the names ``ParsedMessage.flags`` may hold


@dataclass(frozen=True)
class ParsedMessage:
    intent: Intent
    unit_price: Decimal | None = None
    currency: Currency | None = None
    foreign_currency: bool = False  # a currency other than USD/ZiG was named
    quantity: int | None = None
    price_is_total: bool = False
    ambiguous_price: bool = False  # several candidate prices; do not guess
    vague_acceptance: bool = False  # "ok", "fine": not a binding acceptance
    per_unit_explicit: bool = False  # price carried "each"/"per"/"/" (else it might be a total)
    invalid_quantity: bool = False  # 0, or otherwise unusable
    flags: frozenset[str] = field(default_factory=frozenset)
    source: str = "rules"  # rules | llm


class Extractor(Protocol):
    def extract(self, text: str, brief: PublicBrief) -> ParsedMessage: ...
