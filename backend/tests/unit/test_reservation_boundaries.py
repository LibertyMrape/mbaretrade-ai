"""Just-inside / exact / just-outside boundary checks for every brief and role."""

from decimal import Decimal

import pytest

from app.domain.policies.acceptance import Violation, validate_terms
from app.domain.trading.brief import Role
from app.domain.trading.money import CENT
from app.domain.trading.offer import Offer
from tests.conftest import SCENARIO_IDS


def _offer(brief, price: Decimal, qty: int | None = None) -> Offer:
    pub = brief.public
    return Offer(price, pub.currency, qty or pub.max_qty, pub.unit)


@pytest.mark.parametrize("sid", SCENARIO_IDS)
@pytest.mark.parametrize("role", list(Role))
def test_boundary(briefs, sid, role):
    brief = briefs.scenarios[sid].brief_for(role)
    limit = brief.reservation.reveal_to_policy()
    inside = limit - CENT if role is Role.BUYER else limit + CENT
    outside = limit + CENT if role is Role.BUYER else limit - CENT

    assert validate_terms(brief, _offer(brief, inside)).allowed
    assert validate_terms(brief, _offer(brief, limit)).allowed
    decision = validate_terms(brief, _offer(brief, outside))
    assert decision.violations == (Violation.RESERVATION_BREACH,)


@pytest.mark.parametrize("sid", SCENARIO_IDS)
def test_quantity_above_brief_blocked(briefs, sid):
    brief = briefs.scenarios[sid].brief_for(Role.BUYER)
    limit = brief.reservation.reveal_to_policy()
    d = validate_terms(brief, _offer(brief, limit, brief.public.max_qty + 1))
    assert Violation.QUANTITY_EXCEEDS_BRIEF in d.violations


@pytest.mark.parametrize("sid", SCENARIO_IDS)
def test_other_currency_never_comparable(briefs, sid):
    """A number in the wrong currency is blocked even if it looks 'inside'."""
    brief = briefs.scenarios[sid].brief_for(Role.SELLER)
    pub = brief.public
    other = next(c for c in type(pub.currency) if c is not pub.currency)
    d = validate_terms(brief, Offer(Decimal("100000"), other, 1, pub.unit))
    assert d.violations == (Violation.CURRENCY_MISMATCH,)


def test_unit_mismatch_blocked(briefs):
    brief = briefs.scenarios["MB01"].brief_for(Role.SELLER)
    d = validate_terms(brief, Offer(Decimal("12"), brief.public.currency, 1, "10 kg pocket"))
    assert Violation.UNIT_MISMATCH in d.violations
