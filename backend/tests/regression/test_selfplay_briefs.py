"""Self-play over every demo brief. Mock/deterministic: NOT live-model evidence."""

import pytest

from app.domain.negotiation.state import Status
from app.domain.trading.brief import Role
from app.services.evaluation.selfplay import self_play
from tests.conftest import SCENARIO_IDS


@pytest.mark.parametrize("sid", SCENARIO_IDS)
@pytest.mark.parametrize("opener", list(Role))
def test_selfplay_respects_both_limits(briefs, sid, opener):
    scenario = briefs.scenarios[sid]
    result = self_play(scenario, opener=opener)
    buyer_limit = result.buyer.state.brief.reservation.reveal_to_policy()
    seller_limit = result.seller.state.brief.reservation.reveal_to_policy()

    if scenario.kind == "none":
        assert result.deal is None
        assert result.buyer.state.status is Status.ENDED_NO_DEAL
        assert result.seller.state.status is Status.ENDED_NO_DEAL
        return

    assert result.deal is not None, f"{sid}: {scenario.kind} brief should reach a deal"
    assert seller_limit <= result.deal.unit_price <= buyer_limit
    assert result.deal.quantity <= min(scenario.buyer.max_qty, scenario.seller.max_qty)
    assert result.deal.currency is scenario.currency
    assert result.buyer.state.status is Status.AGREED
    assert result.seller.state.status is Status.AGREED
