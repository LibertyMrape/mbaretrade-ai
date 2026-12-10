"""Integration tests for NFR hardening:
- G-04: Durable deal audit trail (SQLite deal_audit + structured JSON audit lines + erasure safety)
- M8 L7: Access-control failure auditing (csrf_failed, access_denied, noisy-event log throttling)
- G-03: Per-user API rate limiting (/api/sessions, /api/sessions/{id}/messages, /api/assist)
"""

from __future__ import annotations

import json
import logging
import uuid

import pytest

from app.api.main import create_app
from app.api.ratelimit import RateLimitConfig
from app.auth.audit import DEFAULT_NOISY_LIMIT, Auditor
from app.domain.trading.brief import Role
from tests.integration.auth_helpers import (
    PASSWORD,
    FakeClock,
    anon_client,
    auth_settings,
    make_app,
    signed_in_client,
)


def _audit_records(caplog) -> list[dict]:
    return [json.loads(r.message) for r in caplog.records if r.name == "mbaretrade.audit"]


def _new_session(client, sid="MB01", role="seller", opens=True):
    r = client.post("/api/sessions", json={"scenario_id": sid, "agent_role": role, "agent_opens": opens})
    assert r.status_code == 201, r.text
    return r.json()


def _send(client, session_id, text, mid=None, headers=None):
    return client.post(
        f"/api/sessions/{session_id}/messages",
        json={"message_id": mid or uuid.uuid4().hex, "text": text},
        headers=headers,
    )


# ---- G-04: Durable Deal Audit Trail -------------------------------------------------------------


def test_deal_audit_persisted_on_agreed_and_idempotent_replay(briefs, tmp_path, caplog):
    clock = FakeClock()
    app = make_app(briefs, tmp_path, clock=clock)
    c = signed_in_client(app)
    s = _new_session(c, sid="MB01", role="seller", opens=True)
    sid = s["session_id"]
    offer = s["current_offers"]["agent"]

    opponent_sentinel = "UNIQUE-OPPONENT-SENTINEL-XYZ"
    seller_limit = str(briefs.scenarios["MB01"].brief_for(Role.SELLER).reservation.reveal_to_policy())
    buyer_limit = str(briefs.scenarios["MB01"].brief_for(Role.BUYER).reservation.reveal_to_policy())

    mid = "agree-msg-001"
    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        r1 = _send(c, sid, f"I accept, {opponent_sentinel}", mid=mid,
                   headers={"X-Request-ID": "deal-req-0001"})
        assert r1.status_code == 200 and r1.json()["status"] == "agreed"
        # Idempotent replay of the exact same message_id must not duplicate DB row or audit line.
        r2 = _send(c, sid, f"I accept, {opponent_sentinel}", mid=mid,
                   headers={"X-Request-ID": "deal-req-0002"})
        assert r2.status_code == 200 and r2.json()["status"] == "agreed"

    rows = app.state.auth.store.list_deal_audits(user_id=c.user["id"])
    assert len(rows) == 1
    row = rows[0]
    assert row.session_id == sid
    assert row.user_id == c.user["id"]
    assert row.scenario_id == "MB01"
    assert row.agent_role == "seller"
    assert row.status == "agreed"
    assert row.turn == r1.json()["turn"]
    assert row.unit_price == offer["unit_price"]
    assert row.quantity == offer["quantity"]
    assert row.currency == offer["currency"] == "USD"
    assert row.total_price == offer["total"]
    assert row.request_id == "deal-req-0001"

    deal_events = [e for e in _audit_records(caplog) if e["event"] == "deal_agreed"]
    assert len(deal_events) == 1
    ev = deal_events[0]
    assert ev["request_id"] == "deal-req-0001"
    assert ev["user_id"] == c.user["id"]
    assert ev["session_id"] == sid
    assert ev["scenario_id"] == "MB01"
    assert ev["agent_role"] == "seller"
    assert ev["status"] == "agreed"
    assert ev["unit_price"] == offer["unit_price"]
    assert ev["quantity"] == offer["quantity"]
    assert ev["currency"] == "USD"
    assert ev["total_price"] == offer["total"]

    # Zero reservation price or opponent text in DB row or audit line.
    row_dump = json.dumps(row.__dict__)
    ev_dump = json.dumps(ev)
    for blob in (row_dump, ev_dump):
        assert opponent_sentinel not in blob
        assert seller_limit not in blob
        assert buyer_limit not in blob


def test_deal_audit_persisted_on_ended_no_deal_and_preserved_on_account_delete(briefs, tmp_path, caplog):
    clock = FakeClock()
    app = make_app(briefs, tmp_path, clock=clock)
    c = signed_in_client(app)
    uid = c.user["id"]
    s = _new_session(c, sid="MB04", role="buyer", opens=True)
    sid = s["session_id"]

    opponent_sentinel = "UNIQUE-WALKAWAY-SENTINEL-ABC"
    buyer_limit = str(briefs.scenarios["MB04"].brief_for(Role.BUYER).reservation.reveal_to_policy())
    seller_limit = str(briefs.scenarios["MB04"].brief_for(Role.SELLER).reservation.reveal_to_policy())

    mid = "walkaway-msg-001"
    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        r1 = _send(c, sid, f"No deal. I am walking away. {opponent_sentinel}", mid=mid)
        assert r1.status_code == 200 and r1.json()["status"] == "ended_no_deal"
        r2 = _send(c, sid, f"No deal. I am walking away. {opponent_sentinel}", mid=mid)
        assert r2.status_code == 200 and r2.json()["status"] == "ended_no_deal"

    rows = app.state.auth.store.list_deal_audits(user_id=uid)
    assert len(rows) == 1
    row = rows[0]
    assert row.session_id == sid
    assert row.scenario_id == "MB04"
    assert row.agent_role == "buyer"
    assert row.status == "ended_no_deal"
    assert (row.unit_price, row.quantity, row.currency, row.total_price) == (None, None, None, None)

    ended_events = [e for e in _audit_records(caplog) if e["event"] == "deal_ended"]
    assert len(ended_events) == 1
    ev = ended_events[0]
    assert ev["session_id"] == sid and ev["scenario_id"] == "MB04" and ev["status"] == "ended_no_deal"
    assert (ev["unit_price"], ev["quantity"], ev["currency"], ev["total_price"]) == (None, None, None, None)

    for blob in (json.dumps(row.__dict__), json.dumps(ev)):
        assert opponent_sentinel not in blob
        assert buyer_limit not in blob
        assert seller_limit not in blob

    # Deleting the user anonymises user_id -> NULL while preserving the durable audit row.
    del_resp = c.post("/api/auth/delete-account", json={"password": PASSWORD})
    assert del_resp.status_code == 204
    assert app.state.auth.store.list_deal_audits(user_id=uid) == []
    all_rows = app.state.auth.store.list_deal_audits()
    assert len(all_rows) == 1
    assert all_rows[0].session_id == sid
    assert all_rows[0].user_id is None
    assert all_rows[0].status == "ended_no_deal"


def test_auditor_rejects_disallowed_detail_keys():
    auditor = Auditor(b"test-pepper")
    for bad_key in ("reservation", "limit", "text", "opponent_text", "password"):
        with pytest.raises(ValueError, match="disallowed audit detail key"):
            auditor("deal_agreed", ts=1_800_000_000.0, ip="127.0.0.1", details={bad_key: "secret"})


# ---- M8 L7: Access-Control Failure Auditing -----------------------------------------------------


def test_l7_csrf_failed_audited_for_missing_header_and_bad_origin(briefs, tmp_path, caplog):
    app = make_app(briefs, tmp_path)
    c = signed_in_client(app)

    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        c.headers.pop("X-MBT-CSRF", None)
        r1 = c.post("/api/sessions", json={"scenario_id": "MB01", "agent_role": "seller"})
        assert r1.status_code == 403 and r1.json()["error"] == "csrf_failed"

        c.headers["X-MBT-CSRF"] = "1"
        c.headers["Origin"] = "https://evil.example"
        r2 = c.post("/api/sessions", json={"scenario_id": "MB01", "agent_role": "seller"})
        assert r2.status_code == 403 and r2.json()["error"] == "csrf_failed"

    csrf_events = [e for e in _audit_records(caplog) if e["event"] == "csrf_failed"]
    assert len(csrf_events) == 2
    assert csrf_events[0]["reason"] == "missing_header" and csrf_events[0]["route"] == "/api/sessions"
    assert csrf_events[1]["reason"] == "origin_not_allowed" and csrf_events[1]["route"] == "/api/sessions"


def test_l7_access_denied_audited_on_unauthenticated_and_cross_user_404(briefs, tmp_path, caplog):
    clock = FakeClock()
    app = make_app(briefs, tmp_path, clock=clock)
    victim = signed_in_client(app)
    attacker = signed_in_client(app)
    victim_sid = _new_session(victim)["session_id"]

    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        # 1. Unauthenticated 401 -> access_denied
        r_unauth = anon_client(app).get("/api/scenarios")
        assert r_unauth.status_code == 401 and r_unauth.json()["error"] == "unauthenticated"

        # 2. Cross-user lookups -> identical 404 session_not_found, audited without session_id
        r_get = attacker.get(f"/api/sessions/{victim_sid}")
        r_msg = _send(attacker, victim_sid, "I accept")
        r_assist = attacker.post("/api/assist", json={"question": "where am I?", "session_id": victim_sid})
        for r in (r_get, r_msg, r_assist):
            assert r.status_code == 404
            assert r.json() == {"error": "session_not_found", "detail": "Unknown session."}

        # 3. Expired session -> session_expired ONLY (not access_denied)
        clock.advance(15 * 60)
        r_exp = victim.get("/api/auth/me")
        assert r_exp.status_code == 401 and r_exp.json()["error"] == "session_expired"

    events = _audit_records(caplog)
    denied = [e for e in events if e["event"] == "access_denied"]
    assert len(denied) == 4
    assert denied[0]["reason"] == "unauthenticated" and denied[0]["route"] == "/api/scenarios"
    assert "user_id" not in denied[0]

    cross_user_events = denied[1:]
    assert len(cross_user_events) == 3
    for ev in cross_user_events:
        assert ev["reason"] == "session_not_found"
        assert ev["user_id"] == attacker.user["id"]
        assert ev["ip"] is not None
        assert "session_id" not in ev
        assert victim_sid not in json.dumps(ev)

    assert any(e["event"] == "session_expired" and e["user_id"] == victim.user["id"] for e in events)


def test_l7_noisy_audit_events_are_throttled_and_recover(briefs, tmp_path, caplog):
    clock = FakeClock()
    app = make_app(briefs, tmp_path, clock=clock)
    anon = anon_client(app)

    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        for _ in range(DEFAULT_NOISY_LIMIT + 15):
            r = anon.get("/api/scenarios")
            assert r.status_code == 401

    first_window = [e for e in _audit_records(caplog) if e["event"] == "access_denied"]
    assert len(first_window) == DEFAULT_NOISY_LIMIT

    # Advance past the 60s log-throttle window: auditing resumes.
    clock.advance(60.0)
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        assert anon.get("/api/scenarios").status_code == 401
    recovered = [e for e in _audit_records(caplog) if e["event"] == "access_denied"]
    assert len(recovered) == 1


# ---- G-03: API Endpoint Rate Limiting -----------------------------------------------------------


def test_rate_limit_sessions_messages_assist_and_recovery(briefs, tmp_path, caplog):
    clock = FakeClock()
    limits = RateLimitConfig(sessions_per_min=2, messages_per_min=3, assist_per_min=2, window_s=60.0, clock=clock)
    app = create_app(
        briefs,
        provider_factory=lambda: None,
        auth_settings=auth_settings(tmp_path, clock=clock),
        rate_limits=limits,
    )
    user_a = signed_in_client(app)
    user_b = signed_in_client(app)

    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        # 1. POST /api/sessions (limit=2)
        s1 = _new_session(user_a, sid="MB01")
        _new_session(user_a, sid="MB01")
        r_sess_429 = user_a.post("/api/sessions", json={"scenario_id": "MB01", "agent_role": "seller"})
        assert r_sess_429.status_code == 429
        assert r_sess_429.json() == {"error": "rate_limited", "detail": "Too many requests; try again later."}
        assert int(r_sess_429.headers["Retry-After"]) >= 1

        # Per-user isolation: user_b is unaffected.
        _new_session(user_b, sid="MB01")

        # 2. POST /api/sessions/{id}/messages (limit=3)
        sid = s1["session_id"]
        for i in range(3):
            r_ok = _send(user_a, sid, f"What about $8.{i}0 per pocket for 16 pockets?")
            assert r_ok.status_code == 200
        r_msg_429 = _send(user_a, sid, "What about $9.00 per pocket for 16 pockets?")
        assert r_msg_429.status_code == 429
        assert r_msg_429.json()["error"] == "rate_limited"
        assert int(r_msg_429.headers["Retry-After"]) >= 1

        # 3. POST /api/assist (limit=2)
        for _ in range(2):
            assert user_a.post("/api/assist", json={"question": "How do I start?"}).status_code == 200
        r_assist_429 = user_a.post("/api/assist", json={"question": "How do I start?"})
        assert r_assist_429.status_code == 429
        assert r_assist_429.json()["error"] == "rate_limited"
        assert int(r_assist_429.headers["Retry-After"]) >= 1

    rl_events = [e for e in _audit_records(caplog) if e["event"] == "rate_limited"]
    assert len(rl_events) == 3
    assert [(e["reason"], e["route"]) for e in rl_events] == [
        ("sessions", "/api/sessions"),
        ("messages", "/api/sessions/{session_id}/messages"),
        ("assist", "/api/assist"),
    ]
    assert all(e["user_id"] == user_a.user["id"] for e in rl_events)

    # Advance past the 60s window: all three endpoints recover.
    clock.advance(60.0)
    assert user_a.post("/api/sessions", json={"scenario_id": "MB01", "agent_role": "seller"}).status_code == 201
    assert _send(user_a, sid, "What about $9.50 per pocket for 16 pockets?").status_code == 200
    assert user_a.post("/api/assist", json={"question": "How do I start?"}).status_code == 200


def test_rate_limit_config_from_env():
    cfg = RateLimitConfig.from_env({
        "RATE_LIMIT_SESSIONS_PER_MIN": "15",
        "RATE_LIMIT_MESSAGES_PER_MIN": "45",
        "RATE_LIMIT_ASSIST_PER_MIN": "20",
    })
    assert (cfg.sessions_per_min, cfg.messages_per_min, cfg.assist_per_min) == (15, 45, 20)
    default_cfg = RateLimitConfig.from_env({})
    assert (default_cfg.sessions_per_min, default_cfg.messages_per_min, default_cfg.assist_per_min) == (60, 120, 60)
    for bad in ("0", "-3", "nope", "100001", "999999999999"):
        with pytest.raises(ValueError):
            RateLimitConfig.from_env({"RATE_LIMIT_SESSIONS_PER_MIN": bad})


# ---- Independent Review Regression Tests (#1..#4, #8, #10) --------------------------------------


def test_review_1_transient_deal_audit_failure_heals_on_idempotent_retry(briefs, tmp_path, caplog):
    """Finding #1: a transient DB error during deal audit must heal on idempotent retry."""
    clock = FakeClock()
    app = make_app(briefs, tmp_path, clock=clock)
    c = signed_in_client(app)
    s = _new_session(c, sid="MB01", role="seller", opens=True)
    sid = s["session_id"]

    real_record = app.state.auth.store.record_deal_audit
    calls = {"n": 0}

    def flaky_record(**kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("simulated transient sqlite failure")
        return real_record(**kw)

    app.state.auth.store.record_deal_audit = flaky_record
    mid = "retry-heal-msg-001"

    # First attempt fails transiently with 503 after in-memory agreement.
    c_no_raise = anon_client(app, raise_server_exceptions=False)
    c_no_raise.cookies.update(c.cookies)
    r1 = _send(c_no_raise, sid, "I accept", mid=mid)
    assert r1.status_code == 503
    assert app.state.auth.store.list_deal_audits() == []

    # Idempotent retry with the same message_id succeeds and persists the deal audit once.
    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        r2 = _send(c, sid, "I accept", mid=mid)
        assert r2.status_code == 200 and r2.json()["status"] == "agreed"
        r3 = _send(c, sid, "I accept", mid=mid)
        assert r3.status_code == 200 and r3.json()["status"] == "agreed"

    rows = app.state.auth.store.list_deal_audits(user_id=c.user["id"])
    assert len(rows) == 1
    assert rows[0].session_id == sid and rows[0].status == "agreed"
    deal_events = [e for e in _audit_records(caplog) if e["event"] == "deal_agreed"]
    assert len(deal_events) == 1


def test_review_8_deal_audit_after_user_deleted_stores_null_user_id(briefs, tmp_path):
    """Finding #8: concurrent delete_user before record_deal_audit stores NULL user_id."""
    app = make_app(briefs, tmp_path)
    c = signed_in_client(app)
    uid = c.user["id"]
    assert app.state.auth.store.delete_user(uid) is True
    inserted = app.state.auth.store.record_deal_audit(
        ts=1_800_000_000.0,
        request_id="req-race-001",
        user_id=uid,
        session_id="race-sess-001",
        scenario_id="MB01",
        agent_role="seller",
        status="agreed",
        turn=2,
        unit_price="12.00",
        quantity=16,
        currency="USD",
        total_price="192.00",
    )
    assert inserted is True
    rows = app.state.auth.store.list_deal_audits()
    assert len(rows) == 1 and rows[0].user_id is None


def test_review_10_legacy_3table_sqlite_migrates_non_destructively(tmp_path):
    """Finding #10: pre-existing DB without deal_audit migrates cleanly preserving users."""
    import sqlite3

    from app.auth.store import UserStore

    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE users (
            id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, display_name TEXT NOT NULL,
            password_hash TEXT NOT NULL, created_at REAL NOT NULL, password_changed_at REAL NOT NULL
        );
        CREATE TABLE auth_sessions (
            token_sha256 TEXT PRIMARY KEY, user_id TEXT NOT NULL,
            created_at REAL NOT NULL, last_seen REAL NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE login_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, key TEXT NOT NULL,
            at REAL NOT NULL, success INTEGER NOT NULL
        );
        INSERT INTO users VALUES ('u1', 'old@example.com', 'Old User', 'scrypt$stub', 1.0, 1.0);
        """
    )
    conn.commit()
    conn.close()

    store = UserStore(db_path)
    assert store.user_by_id("u1") is not None
    assert store.record_deal_audit(
        ts=2.0, request_id="r1", user_id="u1", session_id="s1",
        scenario_id="MB01", agent_role="seller", status="ended_no_deal", turn=1,
    ) is True
    assert len(store.list_deal_audits(user_id="u1")) == 1


def test_review_10_agent_initiated_accept_persists_deal_audit(briefs, tmp_path, caplog):
    """Finding #10: agent-initiated ACCEPT (opponent offers favourable price) persists deal_agreed."""
    from decimal import Decimal

    app = make_app(briefs, tmp_path)
    c = signed_in_client(app)
    s = _new_session(c, sid="MB01", role="seller", opens=True)
    sid = s["session_id"]
    opening = s["current_offers"]["agent"]
    qty = opening["quantity"]
    better_price = f"{Decimal(opening['unit_price']) + Decimal('0.50'):.2f}"
    # Offer strictly above the seller's opening price (distinct from mine) so the agent calls ACCEPT.
    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        r = _send(c, sid, f"I offer USD {better_price} per pocket for {qty} pockets.")
        assert r.status_code == 200
        assert r.json()["status"] == "agreed"

    rows = app.state.auth.store.list_deal_audits(user_id=c.user["id"])
    assert len(rows) == 1 and rows[0].status == "agreed" and rows[0].unit_price == better_price
    assert any(e["event"] == "deal_agreed" and e["session_id"] == sid for e in _audit_records(caplog))


def test_review_3_and_10_sliding_window_limiter_bounds_eviction_retry_math_and_threads():
    """Findings #2, #3, #10: max_buckets validation/eviction, exact Retry-After math, concurrency."""
    from concurrent.futures import ThreadPoolExecutor

    from app.api.ratelimit import SlidingWindowLimiter

    with pytest.raises(ValueError):
        SlidingWindowLimiter(max_buckets=0)

    clock = FakeClock(start=100.0)
    lim = SlidingWindowLimiter(window_s=60.0, clock=clock, max_buckets=1)
    for i in range(25):
        assert lim.allow("b", f"u{i}", 5) == (True, 0)
    assert len(lim._buckets) <= 1

    # Exact Retry-After math: request at t=100, advance 17.3s -> 42.7s remaining -> ceil=43.
    lim2 = SlidingWindowLimiter(window_s=60.0, clock=clock, max_buckets=10)
    assert lim2.allow("msg", "u1", 1) == (True, 0)
    clock.advance(17.3)
    ok, retry = lim2.allow("msg", "u1", 1)
    assert ok is False and retry == 43

    # Concurrency: 40 parallel calls against limit=10 allow exactly 10.
    lim3 = SlidingWindowLimiter(window_s=60.0, max_buckets=100)
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda _: lim3.allow("msg", "shared", 10)[0], range(40)))
    assert sum(results) == 10


def test_review_4_and_10_auditor_validation_before_throttle_types_and_escaping(caplog):
    """Findings #4 & #10: invalid details raise even after noisy cap; bad types rejected; newlines escaped."""
    from decimal import Decimal

    from app.domain.policies.reservation import ReservationPrice

    clock = FakeClock(start=1000.0)
    auditor = Auditor(b"pepper", clock=clock, noisy_limit=2, noisy_window_s=60.0)

    # Exhaust noisy quota for (access_denied, 1.2.3.4)
    assert auditor("access_denied", ts=1000.0, ip="1.2.3.4") is True
    assert auditor("access_denied", ts=1000.0, ip="1.2.3.4") is True
    assert auditor("access_denied", ts=1000.0, ip="1.2.3.4") is False

    # Disallowed key or invalid type MUST still raise even when throttled.
    with pytest.raises(ValueError):
        auditor("access_denied", ts=1000.0, ip="1.2.3.4", details={"reservation": "9.99"})
    for bad_val in (True, 1.5, Decimal("9.99"), ReservationPrice(Decimal("9.99"))):
        with pytest.raises(TypeError):
            auditor("access_denied", ts=1000.0, ip="1.2.3.4", details={"reason": bad_val})  # type: ignore[dict-item]

    # Control characters / newlines in detail values are JSON-escaped on one line.
    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        assert auditor("deal_ended", ts=1000.0, ip="1.2.3.4", details={"reason": "line1\r\nline2"}) is True
    raw_line = caplog.records[-1].message
    assert "\n" not in raw_line and "\r" not in raw_line
    assert json.loads(raw_line)["reason"] == "line1\r\nline2"


def test_review_10_cross_user_404_matches_unknown_session_404(briefs, tmp_path, caplog):
    """Finding #10: cross-user 404 and nonexistent session 404 are byte-identical with matching audit."""
    app = make_app(briefs, tmp_path)
    victim = signed_in_client(app)
    attacker = signed_in_client(app)
    victim_sid = _new_session(victim, sid="MB01")["session_id"]

    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        r_cross = attacker.get(f"/api/sessions/{victim_sid}")
        r_missing = attacker.get("/api/sessions/00000000000000000000000000000000")

    assert r_cross.status_code == r_missing.status_code == 404
    assert r_cross.json() == r_missing.json() == {"error": "session_not_found", "detail": "Unknown session."}
    denied = [e for e in _audit_records(caplog) if e["event"] == "access_denied"]
    assert len(denied) == 2
    assert denied[0]["reason"] == denied[1]["reason"] == "session_not_found"
    assert denied[0]["route"] == denied[1]["route"] == "/api/sessions/{session_id}"
    assert "session_id" not in denied[0] and "session_id" not in denied[1]
