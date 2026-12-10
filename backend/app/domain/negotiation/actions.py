"""The agent's action schema. ``reason`` is an internal code and is never sent to the opponent."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from app.domain.trading.offer import Offer


class ActionType(str, Enum):
    ACCEPT = "ACCEPT"
    COUNTEROFFER = "COUNTEROFFER"
    REJECT = "REJECT"
    REQUEST_CLARIFICATION = "REQUEST_CLARIFICATION"


@dataclass(frozen=True)
class AgentAction:
    type: ActionType
    offer: Offer | None = None  # COUNTEROFFER: exact proposed terms; ACCEPT: the accepted terms
    accept_offer_id: str | None = None  # ACCEPT: the opponent record being accepted
    ends_negotiation: bool = False  # REJECT + True = walk away
    reason: str = ""

    def __post_init__(self) -> None:
        if self.type is ActionType.COUNTEROFFER and self.offer is None:
            raise ValueError("COUNTEROFFER requires exact terms")
        if self.type is ActionType.ACCEPT and (self.offer is None or self.accept_offer_id is None):
            raise ValueError("ACCEPT requires the accepted record and terms")
        if self.type is not ActionType.ACCEPT and self.accept_offer_id is not None:
            raise ValueError("only ACCEPT may reference an accepted offer")
