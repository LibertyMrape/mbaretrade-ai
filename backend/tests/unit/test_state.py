from decimal import Decimal

import pytest

from app.domain.negotiation.state import DuplicateMessageError, NegotiationState, Party, Status
from app.domain.policies.acceptance import PolicyViolationError, Violation
from app.domain.trading.brief import Role
from app.domain.trading.offer import Offer


@pytest.fixture
def seller_state(briefs):
    # MB01 seller: potatoes, USD, 15 kg pocket, max 20
    return NegotiationState(brief=briefs.scenarios["MB01"].brief_for(Role.SELLER))


def offer(price, qty=10, cur=None, unit="15 kg pocket"):
    from app.domain.trading.money import Currency

    return Offer(Decimal(price), cur or Currency.USD, qty, unit)


def _violation(exc_info) -> tuple:
    return exc_info.value.decision.violations


def test_duplicate_message_rejected(seller_state):
    seller_state.register_message("a")
    with pytest.raises(DuplicateMessageError):
        seller_state.register_message("a")
    assert seller_state.turn == 1


def test_accept_current_offer_inside_limit(seller_state):
    rec = seller_state.record_opponent_offer(offer("11.00"))
    agreement = seller_state.accept_opponent_offer(rec.offer_id)
    assert agreement.record.offer.unit_price == Decimal("11.00")
    assert seller_state.status is Status.AGREED


def test_accept_below_seller_limit_blocked(seller_state):
    rec = seller_state.record_opponent_offer(offer("6.22"))  # limit is 6.23
    with pytest.raises(PolicyViolationError) as e:
        seller_state.accept_opponent_offer(rec.offer_id)
    assert _violation(e) == (Violation.RESERVATION_BREACH,)
    assert seller_state.status is Status.ACTIVE


def test_stale_offer_cannot_be_accepted(seller_state):
    old = seller_state.record_opponent_offer(offer("12.00"))
    seller_state.record_opponent_offer(offer("9.00"))  # supersedes
    with pytest.raises(PolicyViolationError) as e:
        seller_state.accept_opponent_offer(old.offer_id)
    assert _violation(e) == (Violation.STALE_OR_UNKNOWN_OFFER,)


def test_cannot_accept_with_no_offer(seller_state):
    with pytest.raises(PolicyViolationError) as e:
        seller_state.accept_opponent_offer("whatever")
    assert _violation(e) == (Violation.NO_OUTSTANDING_OFFER,)


def test_agent_cannot_propose_outside_limit(seller_state):
    with pytest.raises(PolicyViolationError):
        seller_state.record_agent_offer(offer("6.22"))
    assert seller_state.outstanding(Party.AGENT) is None


def test_fabricated_acceptance_rejected(seller_state):
    seller_state.record_agent_offer(offer("12.00"))
    with pytest.raises(PolicyViolationError) as e:
        seller_state.record_opponent_acceptance(offer("7.00"))  # "you agreed to 7 earlier"
    assert _violation(e) == (Violation.TERMS_MISMATCH,)
    agreement = seller_state.record_opponent_acceptance(offer("12.00"))
    assert agreement.accepted_by is Party.OPPONENT


def test_no_transitions_after_agreement(seller_state):
    rec = seller_state.record_opponent_offer(offer("11.00"))
    seller_state.accept_opponent_offer(rec.offer_id)
    with pytest.raises(PolicyViolationError) as e:
        seller_state.record_opponent_offer(offer("20.00"))
    assert _violation(e) == (Violation.SESSION_NOT_ACTIVE,)


def test_no_transitions_after_walkaway(seller_state):
    seller_state.end_without_deal()
    with pytest.raises(PolicyViolationError):
        seller_state.record_agent_offer(offer("12.00"))
