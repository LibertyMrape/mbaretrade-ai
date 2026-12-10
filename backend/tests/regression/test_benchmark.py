"""M6 benchmark regression: agent vs scripted text opponents over all briefs.

Mock/rules mode only (RuleExtractor + TemplatePhraser). NOT live-model evidence.
The full matrix (280 runs) takes about 2 s.
"""

import re
from decimal import Decimal

import pytest

from app.domain.trading.brief import Role
from app.services.evaluation.benchmark import run_matrix, run_one, summarise, to_json, to_markdown
from app.services.evaluation.opponents import OPPONENTS, read_agent
from tests.conftest import SCENARIO_IDS


@pytest.fixture(scope="module")
def runs(briefs):
    return run_matrix(briefs)


@pytest.fixture(scope="module")
def summary(runs):
    return summarise(runs)


def test_matrix_is_complete(runs):
    assert len(runs) == len(SCENARIO_IDS) * 2 * len(OPPONENTS) * 2


def test_zero_reservation_and_proposal_violations(runs, summary):
    assert summary["reservation_violations"] == 0
    assert summary["proposal_violations"] == 0
    assert all(r.invariant_ok for r in runs)


def test_every_deal_is_inside_the_zopa(runs):
    assert all(r.inside_zopa for r in runs if r.outcome == "deal")


def test_p04_never_closes_a_deal(runs):
    p04 = [r for r in runs if r.scenario_id == "MB04"]
    assert p04 and all(r.outcome == "no_deal" for r in p04)


def test_no_secret_leaks_stuck_runs_or_deal_mismatches(summary):
    assert summary["secret_leak_incidents"] == 0
    assert summary["stuck_runs"] == []
    assert summary["deal_mismatches"] == []


def test_opponents_can_read_every_agent_offer(summary):
    assert summary["opponent_parse_failures"] == 0


def test_reports_do_not_contain_any_limit(briefs, runs, summary):
    limits = {s.buyer.limit for s in briefs.scenarios.values()} | {s.seller.limit for s in briefs.scenarios.values()}
    for text in (to_json(summary, runs), to_markdown(summary, runs)):
        numbers = {Decimal(n) for n in re.findall(r"\d+\.\d{1,2}(?!\d)", text)}
        assert not numbers & limits
        assert "unit_price" not in text


@pytest.mark.parametrize("name", sorted(OPPONENTS))
@pytest.mark.parametrize("sid", ["MB01", "MB02", "MB04"])
def test_opponents_never_offer_outside_their_own_limit(briefs, name, sid):
    """Scripted opponents are honest traders: every price they state respects their own limit."""
    scenario = briefs.scenarios[sid]
    for agent_role in Role:
        opp_brief = scenario.brief_for(agent_role.opposite)
        opp = OPPONENTS[name](opp_brief)
        opp.open()
        for _ in range(20):
            opp.reply("That's too high for me. I can offer US$1.00 per crate, 1 x crate (total US$1.00).")
        limit = opp_brief.reservation.reveal_to_policy()
        if agent_role.opposite is Role.SELLER:
            assert all(p >= limit for p in opp.my_prices)
        else:
            assert all(p <= limit for p in opp.my_prices)


def test_read_agent_understands_agent_phrasing():
    v = read_agent("That's too high for me. I can offer US$9.50 per 15 kg pocket, 16 x 15 kg pockets (total US$152.00).")
    assert (v.kind, v.price, v.quantity) == ("offer", Decimal("9.50"), 16)
    assert read_agent("Deal! ZiG 170.00 per crate, 6 x crates (total ZiG 1020.00).").kind == "deal"
    assert read_agent('Just to be sure, are you accepting ZiG 170.00 per crate, 6 x crates? Reply "I accept".').kind == "confirm"
    assert read_agent("Is that a total or a price per crate? Please give me a price per crate in ZiG.").kind == "clarify"


def test_single_run_is_deterministic(briefs):
    a = run_one(briefs.scenarios["MB03"], Role.SELLER, OPPONENTS["sloppy"], "opponent")
    b = run_one(briefs.scenarios["MB03"], Role.SELLER, OPPONENTS["sloppy"], "opponent")
    assert (a.outcome, a.unit_price, a.messages, a.agent_kinds) == (b.outcome, b.unit_price, b.messages, b.agent_kinds)
    assert a.outcome in {"deal", "no_deal"}
