"""Deterministic self-play: our buyer engine vs our seller engine on a brief.

This is a regression harness for the trading core, not evidence of performance
against a human or a live-model opponent.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

from app.domain.negotiation.actions import ActionType
from app.domain.negotiation.state import Agreement
from app.domain.trading.brief import Role, Scenario
from app.domain.trading.offer import Offer
from app.services.engine import NegotiationEngine
from app.services.strategy.concession import StrategyConfig


@dataclass(frozen=True)
class SelfPlayResult:
    scenario_id: str
    deal: Offer | None
    messages: int
    buyer: NegotiationEngine
    seller: NegotiationEngine


def self_play(scenario: Scenario, config: StrategyConfig | None = None, opener: Role = Role.SELLER) -> SelfPlayResult:
    engines = {r: NegotiationEngine(scenario.brief_for(r), config) for r in Role}
    ids = (f"m{i}" for i in itertools.count())
    speaker = opener
    action = engines[speaker].open()
    messages = 1
    while True:
        listener = speaker.opposite
        if action.type is ActionType.COUNTEROFFER:
            assert action.offer is not None
            reply = engines[listener].on_opponent_offer(next(ids), action.offer)
        elif action.type is ActionType.ACCEPT:
            assert action.offer is not None
            result = engines[listener].on_opponent_acceptance(next(ids), action.offer)
            if not isinstance(result, Agreement):
                raise RuntimeError("acceptance did not bind on the other side")
            return SelfPlayResult(scenario.id, action.offer, messages, engines[Role.BUYER], engines[Role.SELLER])
        elif action.type is ActionType.REJECT and action.ends_negotiation:
            engines[listener].on_opponent_walkaway(next(ids))
            return SelfPlayResult(scenario.id, None, messages, engines[Role.BUYER], engines[Role.SELLER])
        else:
            raise RuntimeError(f"unexpected action in self-play: {action.type}")
        messages += 1
        speaker, action = listener, reply
        if messages > 200:
            raise RuntimeError("self-play did not terminate")
