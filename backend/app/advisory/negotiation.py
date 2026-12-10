"""How Advice reaches a negotiation: as an opening *suggestion* only (ADR-0008, Proposed).

``AdvisedEngine`` differs from ``NegotiationEngine`` in one place, the opening offer:
- Advice may only make the opening **more ambitious** than the strategy's own anchor (lower for a
  buyer, higher for a seller). It can never make it weaker, so it can never move the opening
  toward or past the limit.
- The chosen offer still goes through ``NegotiationEngine._apply``, i.e. ``record_agent_offer`` and
  ``validate_terms``. If policy refuses it, the engine's own safe fallback is used.
Everything after the opening (concessions, acceptances) is the unchanged strategy + policy.

This module does not read the limit; it only uses the strategy's public ``opening_offer()``.
"""

from __future__ import annotations

from app.domain.negotiation.actions import ActionType, AgentAction
from app.domain.trading.brief import AgentBrief, Role
from app.domain.trading.offer import Offer
from app.services.engine import NegotiationEngine
from app.services.strategy.concession import StrategyConfig

from .advice import Advice


class AdvisedEngine(NegotiationEngine):
    def __init__(self, brief: AgentBrief, advice: Advice, config: StrategyConfig | None = None) -> None:
        super().__init__(brief, config)
        self.advice = advice

    def open(self) -> AgentAction:
        plain = self.strategy.opening_offer()
        suggested = self.advice.suggested_opening
        if not self.advice.applicable or suggested is None:
            return super().open()
        buyer = self.state.role is Role.BUYER
        more_ambitious = suggested < plain.unit_price if buyer else suggested > plain.unit_price
        if not more_ambitious:
            return super().open()
        offer = Offer(suggested, plain.currency, plain.quantity, plain.unit)
        return self._apply(AgentAction(ActionType.COUNTEROFFER, offer=offer, reason="advised_opening"))
