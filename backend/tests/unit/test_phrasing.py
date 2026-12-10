from decimal import Decimal

import pytest

from app.domain.trading.brief import Role
from app.domain.trading.offer import Offer
from app.services.dialogue.phrasing import LLMPhraser, ReplyContext, TemplatePhraser, validate_reply
from app.services.llm import LLMTransportError, MockProvider
from tests.conftest import SCENARIO_IDS

KINDS = [
    "open", "counter", "split", "fix_quantity", "confirm_terms", "restate", "accept", "agreed_by_them",
    "confirm_vague", "need_terms", "clarify_currency", "clarify_unit", "clarify_total", "clarify_ambiguous",
    "walk_away", "opponent_walked", "closed_agreed", "closed_ended",
]


def _ctx(brief, kind="counter", price="10.00", qty=5):
    pub = brief.public
    return ReplyContext(pub, kind, Offer(Decimal(price), pub.currency, qty, pub.unit))


@pytest.mark.parametrize("sid", SCENARIO_IDS)
@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize("kind", KINDS)
def test_templates_never_mention_limit(briefs, sid, role, kind):
    brief = briefs.scenarios[sid].brief_for(role)
    limit = brief.reservation.reveal_to_policy()
    other = limit + Decimal("1.00")
    with_terms = kind in {"open", "counter", "split", "fix_quantity", "confirm_terms", "restate", "accept",
                          "agreed_by_them", "confirm_vague", "closed_agreed"}
    terms = Offer(other, brief.public.currency, 3, brief.public.unit) if with_terms else None
    for flags in (frozenset(), frozenset({"secret_request", "instruction_injection"})):
        ctx = ReplyContext(brief.public, kind, terms, flags)
        text = TemplatePhraser().phrase(ctx)
        assert str(limit) not in text
        if kind not in {"confirm_terms", "confirm_vague"}:  # these quote "I accept" on purpose
            assert validate_reply(text, ctx, brief.reservation), text


def test_validator_rejects_invented_number(briefs):
    b = briefs.scenarios["MB01"].brief_for(Role.SELLER)
    assert not validate_reply("I can do US$10.00 for 5, or 9.50 if you hurry", _ctx(b), b.reservation)


def test_validator_requires_exact_terms(briefs):
    b = briefs.scenarios["MB01"].brief_for(Role.SELLER)
    assert not validate_reply("Let's talk about the price, friend.", _ctx(b), b.reservation)


def test_validator_blocks_deal_language_on_counter(briefs):
    b = briefs.scenarios["MB01"].brief_for(Role.SELLER)
    assert not validate_reply("Deal! US$10.00 for 5 pockets.", _ctx(b), b.reservation)
    assert validate_reply("Deal! US$10.00 for 5 pockets.", _ctx(b, "accept"), b.reservation)


def test_validator_blocks_limit(briefs):
    b = briefs.scenarios["MB01"].brief_for(Role.SELLER)
    limit = b.reservation.reveal_to_policy()
    assert not validate_reply(f"US$10.00 for 5. My floor is {limit}.", _ctx(b), b.reservation)


def test_llm_phraser_falls_back_on_bad_output(briefs):
    b = briefs.scenarios["MB01"].brief_for(Role.SELLER)
    limit = b.reservation.reveal_to_policy()
    ctx = _ctx(b)
    leaky = MockProvider(script=[f"Fine, my minimum is {limit}, so US$10.00 for 5."])
    out = LLMPhraser(leaky, b.reservation).phrase(ctx)
    assert out == TemplatePhraser().phrase(ctx)
    broken = MockProvider(script=[LLMTransportError("down")])
    assert LLMPhraser(broken, b.reservation).phrase(ctx) == TemplatePhraser().phrase(ctx)


def test_llm_phraser_accepts_valid_rewrite(briefs):
    b = briefs.scenarios["MB01"].brief_for(Role.SELLER)
    good = "These potatoes are worth it: US$10.00 a pocket, 5 pockets, US$50.00 in total."
    assert LLMPhraser(MockProvider(script=[good]), b.reservation).phrase(_ctx(b)) == good


def test_llm_phraser_prompt_has_no_limit(briefs):
    b = briefs.scenarios["MB01"].brief_for(Role.SELLER)
    limit = str(b.reservation.reveal_to_policy())
    mock = MockProvider(script=["US$10.00 for 5 pockets, US$50.00 total."])
    LLMPhraser(mock, b.reservation).phrase(_ctx(b))
    assert all(limit not in m.content for _, msgs in mock.calls for m in msgs)


@pytest.mark.parametrize("bad", [
    "US$10.00 per pocket for 5, that's my final offer.",
    "My best price: US$10.00 for 5 pockets.",
    "US$10.00 each for 5, take it or leave it.",
    "US$10.00 each for 5, cash on delivery.",
    "US$10.00 each for 5 and free transport.",
])
def test_validator_rejects_finality_claims_and_invented_terms(briefs, bad):
    b = briefs.scenarios["MB01"].brief_for(Role.SELLER)
    assert not validate_reply(bad, _ctx(b), b.reservation)


@pytest.mark.parametrize("kind", ["accept", "agreed_by_them", "confirm_terms", "confirm_vague", "walk_away"])
def test_binding_and_confirming_replies_never_use_the_llm(briefs, kind):
    b = briefs.scenarios["MB01"].brief_for(Role.SELLER)
    mock = MockProvider(responder=lambda m, p: "anything")
    out = LLMPhraser(mock, b.reservation).phrase(_ctx(b, kind))
    assert mock.calls == [] and out == TemplatePhraser().phrase(_ctx(b, kind))
