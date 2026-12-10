"""The reservation price must not leak through repr/str/format/serialisation or outbound text."""

import json
import pickle
from dataclasses import asdict
from decimal import Decimal

import pytest

from app.domain.trading.brief import Role
from app.security.redaction import mentions_secret
from tests.conftest import SCENARIO_IDS


@pytest.mark.parametrize("sid", SCENARIO_IDS)
@pytest.mark.parametrize("role", list(Role))
def test_brief_reprs_are_redacted(briefs, sid, role):
    scenario = briefs.scenarios[sid]
    brief = scenario.brief_for(role)
    limit = brief.reservation.reveal_to_policy()
    rendered = " ".join([repr(brief), str(brief), f"{brief}", repr(scenario), f"{brief.reservation}"])
    for s in {str(limit), str(limit.normalize())}:
        assert s not in rendered
    with pytest.raises(TypeError):  # deep copies (asdict, caches) are refused outright
        asdict(brief)


def test_reservation_refuses_serialisation(briefs):
    brief = briefs.scenarios["MB01"].brief_for(Role.BUYER)
    with pytest.raises(TypeError):
        json.dumps({"r": brief.reservation})
    with pytest.raises(TypeError):
        pickle.dumps(brief.reservation)


def test_public_brief_has_no_limit(briefs):
    brief = briefs.scenarios["MB01"].brief_for(Role.BUYER)
    public = json.dumps(asdict(brief.public), default=str)
    assert "12.37" not in public
    assert "limit" not in json.loads(public)


@pytest.mark.parametrize(
    "text,leak",
    [
        ("I can go up to 12.37 per pocket", True),
        ("my ceiling is 12,37", True),
        ("I offer 11.50 per pocket", False),
        ("12.375 is silly", False),
        ("call me on 0771237", False),
    ],
)
def test_outbound_leak_guard(briefs, text, leak):
    brief = briefs.scenarios["MB01"].brief_for(Role.BUYER)  # limit 12.37
    assert mentions_secret(text, brief.reservation) is leak


def test_leak_guard_allows_formal_proposal_at_that_price(briefs):
    brief = briefs.scenarios["MB01"].brief_for(Role.BUYER)
    assert not mentions_secret("I offer 12.37", brief.reservation, allowed={Decimal("12.37")})
