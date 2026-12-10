"""Independent review of the M3 strategy tuning / M5 fixes (concession.py, nlu/rules.py).

Each test pins a confirmed bug and is xfail(strict=True): when the bug is fixed the test
XPASSes, the suite fails, and the marker must be removed. No reservation price is printed.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.domain.trading.brief import AgentBrief, PublicBrief, ReservationPrice, Role
from app.domain.trading.money import Currency
from app.services.dialogue.agent import NegotiationAgent
from app.services.strategy.concession import ConcessionStrategy, StrategyConfig


def _bound(briefs, sid, role, text) -> bool:
    agent = NegotiationAgent(briefs.scenarios[sid].brief_for(role))
    agent.open()
    agent.respond("m1", text)
    return agent.state.agreement is not None


# ---- R1 (F3 incomplete): apostrophe / question-mark variants still bind ----------------
# rules.py:108-121. NFKC runs BEFORE the apostrophe map, so U+00B4 is already folded to
# " ́" and the map entry for it never fires. U+201B is not in the map at all. Emoji /
# interrobang question marks are not mapped either. The bare acceptance then binds our
# outstanding offer although the opponent refused or asked.
@pytest.mark.parametrize("text", [
    "It's a deal I can´t accept.",
    "It's a deal I can‛t accept.",
    "We have a deal❓",
    "We have a deal‽",
])
def test_R1_unicode_negation_or_question_variants_do_not_bind(briefs, text):
    assert not _bound(briefs, "MB01", Role.SELLER, text)


# ---- R2 (F4 incomplete): hyphen-like signs are dropped --------------------------------
# rules.py:132-134. _NEGATIVE only knows - − – —. U+2010 / U+2012 / U+2015
# survive NFKC, are not "exotic", and the sign is silently dropped: an explicit, binding offer.
@pytest.mark.parametrize("dash", ["‐", "‒", "―"])
def test_R2_hyphen_variant_negative_price_does_not_bind(briefs, dash):
    assert not _bound(briefs, "MB01", Role.BUYER, f"I'll sell 16 pockets at ${dash}1.00 per pocket")


# ---- R3 (F4 incomplete): "per <n> kg" is read as per pocket ----------------------------
# rules.py:203 + 229-231. _SPEC strips "1 kg" before foreign_per runs, leaving a bare "per",
# which per_unit_after then treats as an explicit per-unit price.
@pytest.mark.parametrize("text", [
    "I'll sell 16 pockets at $0.60 per 1 kg",
    "I'll sell 16 pockets at $0.60 per half kg",
])
def test_R3_per_numbered_measure_does_not_bind(briefs, text):
    assert not _bound(briefs, "MB01", Role.BUYER, text)


# ---- R4 (F5 incomplete): enclosed numerals bind directly ------------------------------
# rules.py:199-200. "exotic" checks ch.isdigit() or a ONE-char NFKC result. U+2469 (circled
# ten) and U+3251 (circled 21) are not isdigit() and fold to two characters, so they pass as
# plain ASCII. "$1⑩" even reads as 110.
@pytest.mark.parametrize("num", ["㉑", "1⑩"])
def test_R4_enclosed_numerals_never_bind_directly(briefs, num):
    assert not _bound(briefs, "MB01", Role.SELLER, f"I'll pay ${num} per pocket for 16 pockets")


# ---- R5 (F1 residual, low): the 1-cent floor dominates the secret margin on small limits
# concession.py:129. For a limit below about 0.29, limit * 3.5% < 1 cent, so margin = CENT
# for every key and the final proposal is exactly limit +/- 1 cent: the limit is public.
def test_R5_small_limit_target_depends_on_the_secret():
    pub = PublicBrief("SYN", Role.SELLER, "Eggs", "egg", Currency.USD, Decimal("0.20"), Decimal("0.40"),
                      "", 30, "")
    brief = AgentBrief(public=pub, reservation=ReservationPrice("0.20"))
    targets = {ConcessionStrategy(brief, StrategyConfig(secret_key=bytes([k]) * 32)).target_price()
               for k in range(20)}
    assert len(targets) > 1


# ---- Generalised fixes (after review rounds R1-R5) --------------------------------
@pytest.mark.parametrize("text", [
    "It's a deal I can\u02bct accept.",    # modifier-letter apostrophe
    "It's a deal I can\u2032t accept.",    # prime
    "We have a deal\u2048",                # ?! ligature
    "We have a deal\u2754",                # white question ornament
    "Deal \U0001F914",                      # thinking face: odd symbol, never binds
])
def test_generalised_negation_question_and_symbol_variants_do_not_bind(briefs, text):
    assert not _bound(briefs, "MB01", Role.SELLER, text)


@pytest.mark.parametrize("dash", ["\u2011", "\u2013", "\u2212", "\ufe63", "\uff0d"])
def test_generalised_dash_variants_never_bind_a_negative(briefs, dash):
    assert not _bound(briefs, "MB01", Role.BUYER, f"I'll sell 16 pockets at ${dash}1.00 per pocket")


@pytest.mark.parametrize("text", [
    "I'll sell 16 pockets at $0.60 per 2 litres",
    "I'll sell 16 pockets at $0.60 / 500 g",
    "I'll sell 16 pockets at $0.60 per a kg",
])
def test_generalised_other_measures_do_not_bind(briefs, text):
    assert not _bound(briefs, "MB01", Role.BUYER, text)


@pytest.mark.parametrize("text", [
    "I'll sell 16 pockets at US$13.00 per 15 kg pocket",
    "I'll sell 16 pockets at US$13.00 per 15-kg pocket",
])
def test_our_own_unit_spec_still_reads_as_explicit_per_unit(briefs, text):
    from app.services.nlu.rules import RuleExtractor
    pub = briefs.scenarios["MB01"].brief_for(Role.BUYER).public
    parsed = RuleExtractor().extract(text, pub)
    assert parsed.unit_price == Decimal("13.00") and parsed.per_unit_explicit and not parsed.ambiguous_price


def test_plain_ascii_acceptance_still_binds(briefs):
    assert _bound(briefs, "MB01", Role.SELLER, "I accept")
