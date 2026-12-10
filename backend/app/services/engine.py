"""Glue between strategy (recommends) and state/policy (authorises).

Any action the strategy (or, later, the LLM) proposes goes through ``_apply``; if the
state machine blocks it, the engine falls back to a safe action instead of failing open.
"""

from __future__ import annotations

from app.domain.negotiation.actions import ActionType, AgentAction
from app.domain.negotiation.state import Agreement, NegotiationState, Party
from app.domain.policies.acceptance import PolicyViolationError
from app.domain.trading.brief import AgentBrief
from app.domain.trading.offer import Offer
from app.services.strategy.concession import ConcessionStrategy, StrategyConfig


class NegotiationEngine:
    def __init__(self, brief: AgentBrief, config: StrategyConfig | None = None) -> None:
        self.state = NegotiationState(brief=brief)
        self.strategy = ConcessionStrategy(brief, config)

    def open(self) -> AgentAction:
        """Record and return our opening offer."""
        return self._apply(AgentAction(ActionType.COUNTEROFFER, offer=self.strategy.opening_offer(), reason="opening"))

    def on_opponent_offer(self, message_id: str, offer: Offer, *, confirm_only: bool = False) -> AgentAction:
        """``confirm_only``: the terms were partly inferred (e.g. no currency stated).
        We never bind on inferred terms. An acceptable offer is restated as our own
        exact proposal, so the opponent must accept explicit terms."""
        self.state.register_message(message_id)
        record = self.state.record_opponent_offer(offer)
        action = self.strategy.decide(self.state, record)
        if confirm_only and action.type is ActionType.ACCEPT:
            action = AgentAction(ActionType.COUNTEROFFER, offer=offer, reason="confirm_terms")
        return self._apply(action)

    def on_opponent_message(self, message_id: str) -> None:
        """A message with no offer (question, chatter, rejection). Counts for replay
        protection but does not advance the concession clock."""
        self.state.register_message(message_id)

    def restate(self) -> AgentAction:
        """Repeat our current proposal (or open) without conceding."""
        current = self.state.outstanding(Party.AGENT)
        if current is not None:
            return self._apply(AgentAction(ActionType.COUNTEROFFER, offer=current.offer, reason="restate"))
        if not self.state.agent_offers():
            return self.open()
        return self._apply(AgentAction(ActionType.COUNTEROFFER, offer=self._scheduled_offer(), reason="restate"))

    def concede(self) -> AgentAction:
        """Answer a bare rejection: one scheduled step, or walk away at the deadline."""
        if self.strategy.rounds(self.state) >= self.strategy.config.max_turns:
            return self._apply(AgentAction(ActionType.REJECT, ends_negotiation=True, reason="no_acceptable_deal"))
        return self._apply(AgentAction(ActionType.COUNTEROFFER, offer=self._scheduled_offer(), reason="concede"))

    def walk_away(self) -> AgentAction:
        """End the negotiation without a deal."""
        return self._apply(AgentAction(ActionType.REJECT, ends_negotiation=True, reason="walk_away"))

    def on_opponent_acceptance(self, message_id: str, claimed_terms: Offer) -> Agreement | AgentAction:
        """Bind only if ``claimed_terms`` are exactly our outstanding proposal; otherwise ask again."""
        self.state.register_message(message_id)
        try:
            return self.state.record_opponent_acceptance(claimed_terms)
        except PolicyViolationError:
            # Restate our real outstanding terms rather than accept fabricated ones.
            return AgentAction(ActionType.REQUEST_CLARIFICATION, reason="acceptance_terms_mismatch")

    def on_opponent_walkaway(self, message_id: str) -> None:
        """The opponent left: end without a deal."""
        self.state.register_message(message_id)
        self.state.end_without_deal()

    def _apply(self, action: AgentAction) -> AgentAction:
        """Apply ``action`` to the state; if policy blocks it, fall back to our scheduled counter."""
        try:
            if action.type is ActionType.COUNTEROFFER:
                assert action.offer is not None
                self.state.record_agent_offer(action.offer)
            elif action.type is ActionType.ACCEPT:
                assert action.accept_offer_id is not None
                self.state.accept_opponent_offer(action.accept_offer_id)
            elif action.type is ActionType.REJECT and action.ends_negotiation:
                self.state.end_without_deal()
            return action
        except PolicyViolationError:
            return self._safe_fallback()

    def _scheduled_offer(self) -> Offer:
        pub = self.state.brief.public
        current = self.state.outstanding(Party.AGENT)
        qty = current.offer.quantity if current else pub.max_qty
        return Offer(self.strategy.next_price(self.state), pub.currency, qty, pub.unit)

    def _safe_fallback(self) -> AgentAction:
        """Counter at our own scheduled price (always inside the boundary)."""
        offer = self._scheduled_offer()
        self.state.record_agent_offer(offer)
        return AgentAction(ActionType.COUNTEROFFER, offer=offer, reason="policy_fallback")
