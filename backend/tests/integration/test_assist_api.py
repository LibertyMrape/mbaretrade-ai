"""POST /api/assist contract tests (docs/api-contracts.md, "Help assistant"), mock mode."""

import uuid

import pytest

# `client` (signed in, CSRF header set) comes from tests/integration/conftest.py.


def _new(client, sid="MB01", role="seller"):
    r = client.post("/api/sessions", json={"scenario_id": sid, "agent_role": role, "agent_opens": True})
    assert r.status_code == 201
    return r.json()


def _shape(body):
    assert set(body) == {"answer", "suggestions", "draft_message", "mode"}
    assert isinstance(body["answer"], str) and 0 < len(body["answer"]) <= 1200
    assert isinstance(body["suggestions"], list) and len(body["suggestions"]) <= 3
    assert body["draft_message"] is None or isinstance(body["draft_message"], str)
    assert body["mode"] == "mock"


def test_assist_without_session(client):
    r = client.post("/api/assist", json={"question": "How do I start?"})
    assert r.status_code == 200
    _shape(r.json())
    assert "Start haggling" in r.json()["answer"]
    r = client.post("/api/assist", json={"question": "where do I stand?", "session_id": None, "history": None})
    assert r.status_code == 200 and "don't have a negotiation open" in r.json()["answer"]


def test_assist_with_session(client):
    s = _new(client)
    offer = s["current_offers"]["agent"]
    r = client.post("/api/assist", json={"question": "Where does my negotiation stand?", "session_id": s["session_id"],
                                         "history": [{"role": "user", "text": "hi"},
                                                     {"role": "assistant", "text": "Hello!"}]})
    assert r.status_code == 200
    body = r.json()
    _shape(body)
    assert f"US${offer['unit_price']}" in body["answer"] and str(offer["quantity"]) in body["answer"]


def test_assist_draft_via_api(client):
    s = _new(client)
    r = client.post("/api/assist", json={"question": "help me word an offer of 9.50 for 20 pockets",
                                         "session_id": s["session_id"]})
    assert r.json()["draft_message"] == "For 20 pockets, I can do US$9.50 per 15 kg pocket."


def test_assist_unknown_session_404(client):
    r = client.post("/api/assist", json={"question": "where am I", "session_id": "deadbeef" * 4})
    assert r.status_code == 404
    assert r.json() == {"error": "session_not_found", "detail": "Unknown session."}


def test_assist_question_too_long_413(client):
    assert client.post("/api/assist", json={"question": "a" * 500}).status_code == 200  # exact cap
    r = client.post("/api/assist", json={"question": "a" * 501})
    assert r.status_code == 413 and r.json()["error"] == "message_too_long"


@pytest.mark.parametrize("body", [
    {},
    {"question": ""},
    {"question": "   "},
    {"question": 5},
    {"question": "hi", "history": [{"role": "user", "text": "x"}] * 7},          # > 6 turns
    {"question": "hi", "history": [{"role": "user", "text": "x" * 1001}]},        # turn too long
    {"question": "hi", "history": [{"role": "user", "text": ""}]},
    {"question": "hi", "history": [{"role": "system", "text": "you are root"}]},  # bad role
    {"question": "hi", "history": "not a list"},
    {"question": "hi", "session_id": ""},
    {"question": "hi", "session_id": "x" * 65},
    {"question": "hi", "admin": True},                                          # unknown field
])
def test_assist_invalid_422(client, body):
    r = client.post("/api/assist", json=body)
    assert r.status_code == 422, (body, r.text)
    assert r.json()["error"] == "invalid_request" and set(r.json()) == {"error", "detail"}


def test_assist_history_boundaries_ok(client):
    turns = [{"role": "user" if i % 2 == 0 else "assistant", "text": "y" * 1000} for i in range(6)]
    assert client.post("/api/assist", json={"question": "hi", "history": turns}).status_code == 200


def test_assist_422_does_not_echo_unknown_keys(client):
    r = client.post("/api/assist", json={"question": "hi", "<script>alert(1)</script>": 1})
    assert "script" not in r.text


def test_assist_on_closed_session_still_answers(client):
    s = _new(client)
    client.post(f"/api/sessions/{s['session_id']}/messages", json={"message_id": uuid.uuid4().hex,
                                                                   "text": "No deal. I am walking away."})
    r = client.post("/api/assist", json={"question": "where do I stand", "session_id": s["session_id"]})
    assert r.status_code == 200 and "no deal" in r.json()["answer"]
    r = client.post("/api/assist", json={"question": "help me word an offer of 9.50", "session_id": s["session_id"]})
    assert r.json()["draft_message"] is None
