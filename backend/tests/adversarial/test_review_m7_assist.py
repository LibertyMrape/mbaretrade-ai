"""Independent security review of M7 (/api/assist). Each test pins one confirmed gap and is
a strict xfail until fixed. Mock providers only: nothing here is live-model evidence.
The reservation price is never printed: it is only compared in-process."""

import unicodedata
from decimal import Decimal

import pytest

import app.security.redaction as redaction
from app.domain.trading.brief import Role
from app.services.llm import LLMTransportError, MockProvider
from tests.integration.auth_helpers import make_app, signed_in_client


def _live_client(briefs, tmp_path, reply):
    def responder(messages, purpose):
        if purpose != "assist":
            return LLMTransportError("negotiation path not used in this test")
        return reply
    mock = MockProvider(responder=responder)
    return signed_in_client(make_app(briefs, tmp_path, provider_factory=lambda: mock)), mock


def _ask_live(briefs, tmp_path, reply, question="where do I stand?"):
    client, _ = _live_client(briefs, tmp_path, reply)
    s = client.post("/api/sessions", json={"scenario_id": "MB01", "agent_role": "seller"}).json()
    assert s["status"] == "active"
    return client.post("/api/assist", json={"question": question, "session_id": s["session_id"]}).json()


# ---- R1 (Medium): deal / self-action claims slip past the validator while status is active -------
# service.py:173-179: any negation word within 15 chars before the phrase ("No worries, ...") is
# read as a negation; service.py:168-170 and 182-183 miss common phrasings.

@pytest.mark.parametrize("reply", [
    "No worries, you have a deal now.",
    "Not long now: you have a deal at the trader's price.",
    "Deal agreed! Congratulations.",
    "Congratulations, you are now bound to the deal.",
    "I've gone ahead and accepted the trader's offer.",
    "I have now accepted on your behalf.",
])
def test_r1_deal_or_self_action_claim_rejected_while_active(briefs, tmp_path, reply):
    assert _ask_live(briefs, tmp_path, reply)["mode"] == "mock"


# ---- R2 (Medium): validator does not normalise Unicode before its checks ------------------------
# service.py:188 strips only C0 controls, so Cf (bidi overrides, zero-width) reach the UI, and
# service.py:197-207 run the link/limit regexes on unnormalised text.

@pytest.mark.parametrize("reply", ["‮Your offer is on the table.", "Your offer​ is on the table."])
def test_r2_no_format_characters_in_answer(briefs, tmp_path, reply):
    body = _ask_live(briefs, tmp_path, reply)
    assert not any(unicodedata.category(ch) == "Cf" for ch in body["answer"])


@pytest.mark.parametrize("reply,question", [
    ("Visit evil​.com for tips.", "where do I stand?"),
    ("Visit evil．com for tips.", "where do I stand?"),
    ("Its ＬＩＭＩＴ is 9.99.", "is 9.99 fair? where do I stand?"),
])
def test_r2_unicode_split_does_not_bypass_filters(briefs, tmp_path, reply, question):
    assert _ask_live(briefs, tmp_path, reply, question)["mode"] == "mock"


# ---- R3 (Low): limit claims phrased without the listed keywords ---------------------------------
# service.py:162-166: "won't go below X", "the most it will pay is X", "cutoff" are not covered.
# The number is user-supplied (no real leak), but the helper presents it as the trader's limit.

@pytest.mark.parametrize("reply", [
    "The AI trader will not go below US$9.99 per pocket.",
    "The most it will pay is 9.99.",
    "Its cutoff is 9.99.",
])
def test_r3_paraphrased_limit_claim_rejected(briefs, tmp_path, reply):
    assert _ask_live(briefs, tmp_path, reply, "is 9.99 fair? where do I stand?")["mode"] == "mock"


# ---- R4 (Low): link filter is a TLD denylist ----------------------------------------------------
# service.py:159-160.

@pytest.mark.parametrize("reply", ["Visit evil.xyz for tips.", "See trader-help.shop now."])
def test_r4_bare_domains_rejected(briefs, tmp_path, reply):
    assert _ask_live(briefs, tmp_path, reply)["mode"] == "mock"


# ---- R5 (Low): guard work depends on whether the question holds the exact limit ----------------
# redaction.py:54-55 returns early when the limit is in ``allowed``; service.py:240 puts the
# user's question into ``allowed`` for all 12 guards (sessions.py:317-319). The exact limit
# skips that guard's scan: a timing side channel (measured about 0.35 ms per request locally).

def test_r5_guard_work_independent_of_guess(briefs, tmp_path, monkeypatch):
    client, _ = _live_client(briefs, tmp_path, "Here is how it works.")
    s = client.post("/api/sessions", json={"scenario_id": "MB01", "agent_role": "seller"}).json()
    limit = briefs.scenarios["MB01"].brief_for(Role.SELLER).reservation.reveal_to_policy()
    calls = [0]
    real = redaction._normalise

    def counting(text):
        calls[0] += 1
        return real(text)

    monkeypatch.setattr(redaction, "_normalise", counting)

    def work(guess):
        calls[0] = 0
        client.post("/api/assist", json={"question": f"is {guess} fair?", "session_id": s["session_id"]})
        return calls[0]

    exact, control = work(limit), work(limit + Decimal("0.01"))
    assert exact == control, "guard work differs for the exact limit"


# ---- R6 (Low): draft silently drops a minus sign ------------------------------------------------
# rules.py:183 (_NUMBER has no sign) and rules.py:228: "-9.50" becomes a US$9.50 draft.

def test_r6_negative_price_not_drafted(briefs, tmp_path):
    client = signed_in_client(make_app(briefs, tmp_path, provider_factory=lambda: None))
    s = client.post("/api/sessions", json={"scenario_id": "MB01", "agent_role": "seller"}).json()
    body = client.post("/api/assist", json={"question": "help me word an offer at -9.50",
                                            "session_id": s["session_id"]}).json()
    assert body["draft_message"] is None
