"""Independent security review of first-party auth (M8).

Regression tests for the findings fixed in the review (H1, L2-L5), plus probes that were checked
and found OK, pinned so they stay OK. Mock LLM mode only. The reservation price is compared
in-process only and never printed.
"""

import gzip
import json
import sqlite3
import threading
import time

import pytest

from app.auth.passwords import PasswordHasher
from app.domain.trading.brief import Role
from tests.integration.auth_helpers import (
    FAST_HASHER,
    PASSWORD,
    anon_client,
    make_app,
    session_cookie,
    signed_in_client,
)


@pytest.fixture
def app(briefs, tmp_path):
    return make_app(briefs, tmp_path)


def _slow_verify(app, monkeypatch, delay=0.25):
    """Widen the window between the throttle check and the verdict, as a production scrypt
    (about 0.1-0.8 s) does. Deterministic stand-in for real hashing cost."""
    hasher = app.state.auth.s.hasher
    real = hasher.verify

    def slow(password, stored):
        time.sleep(delay)
        return real(password, stored)

    monkeypatch.setattr(hasher, "verify", slow)


def _burst(n, fn):
    barrier, out, lock = threading.Barrier(n), [], threading.Lock()

    def worker(i):
        barrier.wait()
        r = fn(i)
        with lock:
            out.append(r)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return out


# ---- H1: concurrent guesses bypassed the 5-failure account lockout -------------------------------

def test_h1_concurrent_wrong_guesses_get_at_most_five_evaluations(app, monkeypatch):
    signed_in_client(app, email="target@example.com")
    _slow_verify(app, monkeypatch)
    attacker = anon_client(app)
    codes = _burst(20, lambda i: attacker.post("/api/auth/signin", json={
        "email": "target@example.com", "password": f"guess number {i:04d}"}).status_code)
    assert codes.count(401) == 5, codes      # before the fix: 20 x 401 (20 guesses evaluated)
    assert codes.count(429) == 15, codes


def test_h1_right_password_inside_a_concurrent_burst_is_still_locked(app, monkeypatch):
    signed_in_client(app, email="target@example.com")
    _slow_verify(app, monkeypatch)
    attacker = anon_client(app)
    # 5 wrong guesses start together; the right password arrives while they are still hashing.
    started = threading.Event()

    def guess(i):
        if i == 5:
            started.wait(5)
            time.sleep(0.05)
            pw = PASSWORD
        else:
            started.set()
            pw = f"guess number {i:04d}"
        return attacker.post("/api/auth/signin", json={"email": "target@example.com", "password": pw}).status_code

    codes = _burst(6, guess)
    assert sorted(codes) == [401] * 5 + [429]


def test_h1_concurrent_wrong_reauth_on_delete_account_is_bounded(app, monkeypatch):
    victim = signed_in_client(app, email="target@example.com")  # stolen session, unknown password
    _slow_verify(app, monkeypatch)
    codes = _burst(12, lambda i: victim.post("/api/auth/delete-account",
                                             json={"password": f"guess number {i:04d}"}).status_code)
    assert codes.count(401) == 5 and codes.count(429) == 7, codes
    assert victim.get("/api/auth/me").status_code == 200   # account intact


def test_h1_provisional_failure_becomes_success(app):
    """A correct sign-in is recorded as a failure first; it must end as a success (it resets the
    account count, and never counts toward the IP limit)."""
    signed_in_client(app, email="target@example.com")
    c = anon_client(app)
    for _ in range(4):
        assert c.post("/api/auth/signin", json={"email": "target@example.com", "password": "wrong one here"}
                      ).status_code == 401
    assert c.post("/api/auth/signin", json={"email": "target@example.com", "password": PASSWORD}).status_code == 200
    for _ in range(4):  # 4 more after the success: still not locked
        assert c.post("/api/auth/signin", json={"email": "target@example.com", "password": "wrong one here"}
                      ).status_code == 401
    assert c.post("/api/auth/signin", json={"email": "target@example.com", "password": PASSWORD}).status_code == 200
    db = sqlite3.connect(app.state.auth.s.db_path)
    ip_fails = db.execute("SELECT COUNT(*) FROM login_attempts WHERE kind='ip' AND success=0").fetchone()[0]
    assert ip_fails == 8


def test_h1_correct_reauth_is_not_left_as_a_failure(app):
    u = signed_in_client(app, email="target@example.com")
    for _ in range(6):  # six correct re-auths (password change to the same value is refused by nothing)
        r = u.post("/api/auth/password", json={"current_password": PASSWORD, "new_password": PASSWORD})
        assert r.status_code == 204
    assert anon_client(app).post("/api/auth/signin", json={"email": "target@example.com", "password": PASSWORD}
                                 ).status_code == 200


# ---- L2: first unknown-email sign-in was twice as slow (lazy dummy hash) -------------------------

def test_l2_dummy_verify_derives_exactly_once_and_never_hashes(monkeypatch):
    h = PasswordHasher(n=2**10, r=8, p=1)
    calls = []
    real = PasswordHasher._derive
    monkeypatch.setattr(PasswordHasher, "_derive", staticmethod(lambda *a: calls.append(1) or real(*a)))
    monkeypatch.setattr(h, "hash", lambda pw: pytest.fail("dummy_verify must not hash"))
    h.dummy_verify("first unknown email")
    assert len(calls) == 1
    h.dummy_verify("second unknown email")
    assert len(calls) == 2


def test_l2_dummy_row_uses_current_parameters():
    h = PasswordHasher(n=2**10, r=8, p=1)
    h.dummy_verify("x")
    assert h._dummy.split("$")[1:4] == ["1024", "8", "1"]


# ---- L3: hostile hash rows --------------------------------------------------------------------

@pytest.mark.parametrize("n,r,p", [(2**17, 8, 16), (2**20, 16, 16), (2**20, 8, 1), (2**19, 16, 1)])
def test_l3_hostile_parameters_are_refused_without_work(n, r, p, monkeypatch):
    monkeypatch.setattr(PasswordHasher, "_derive", staticmethod(lambda *a: pytest.fail("derived")))
    row = f"scrypt${n}${r}${p}$AAAAAAAAAAAAAAAAAAAAAA${'A' * 43}"
    assert FAST_HASHER.verify("anything", row) is False


@pytest.mark.parametrize("row", [None, 5, b"scrypt$1024$8$1$x$y"])
def test_l3_non_text_rows_fail_closed(row):
    assert FAST_HASHER.verify("anything", row) is False


def test_l3_production_parameters_still_allowed():
    PasswordHasher()  # 2^15, 8, 3
    PasswordHasher(n=2**17, r=8, p=1)  # OWASP 2023 recommendation stays reachable


# ---- L4: unhandled errors lacked security headers and the request id ----------------------------

def test_l4_unhandled_error_response_carries_security_headers(app):
    c = signed_in_client(app, raise_server_exceptions=False)

    def boom():
        raise RuntimeError("internal detail that must not leak")

    app.state.store._provider_factory = boom
    r = c.get("/api/health", headers={"X-Request-ID": "trace-12345678"})
    assert r.status_code == 503
    assert r.json() == {"error": "engine_unavailable", "detail": "Temporary failure; please retry."}
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-request-id"] == "trace-12345678"
    assert "internal detail" not in r.text


def test_l4_unhandled_error_still_raises_for_the_server(app):
    c = signed_in_client(app)  # raise_server_exceptions=True: the failure is still visible

    def boom():
        raise RuntimeError("x")

    app.state.store._provider_factory = boom
    with pytest.raises(RuntimeError):
        c.get("/api/health")


# ---- L5: delete-account racing a session create left an orphaned negotiation --------------------

def test_l5_create_in_flight_during_delete_is_refused(app):
    u = signed_in_client(app)
    uid = u.user["id"]
    store = app.state.store
    real, go, entered, res = store._build_agent, threading.Event(), threading.Event(), {}

    def slow(brief):
        entered.set()
        go.wait(10)
        return real(brief)

    store._build_agent = slow
    t = threading.Thread(target=lambda: res.setdefault(
        "create", u.post("/api/sessions", json={"scenario_id": "MB01", "agent_role": "seller"})))
    t.start()
    assert entered.wait(10)
    assert u.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 204
    go.set()
    t.join()
    assert res["create"].status_code == 401 and res["create"].json()["error"] == "unauthenticated"
    assert store.owned_by(uid) == []


# ---- checked and OK (pinned) ------------------------------------------------------------------

@pytest.mark.parametrize("method,path", [
    ("GET", "/api/scenarios/"), ("GET", "/api/%73cenarios"), ("GET", "/api/auth/me/"), ("GET", "/api/metrics"),
    ("GET", "/api/auth/export"), ("HEAD", "/api/scenarios"), ("HEAD", "/api/auth/export"),
    ("OPTIONS", "/api/scenarios"), ("GET", "/API/scenarios"), ("GET", "/api//scenarios"),
    ("GET", "/api/docs"), ("GET", "/api/openapi.json"), ("GET", "/docs"), ("GET", "/openapi.json"),
])
def test_ok_no_anonymous_bypass_by_method_or_path_variant(app, method, path):
    r = anon_client(app).request(method, path)
    assert r.status_code in (401, 404, 405)
    if r.status_code == 404:
        assert r.json()["error"] == "not_found"


@pytest.mark.parametrize("headers", [
    {"X-MBT-CSRF": "1", "Origin": "null"}, {"X-MBT-CSRF": "1", "Origin": ""},
    {"X-MBT-CSRF": "1", "Origin": "http://localhost:3000/"}, {"X-MBT-CSRF": "1", "Origin": "HTTP://LOCALHOST:3000"},
    {"X-MBT-CSRF": "true"}, {"X-MBT-CSRF": " 1"}, {"X-MBT-CSRF": "0"}, {},
])
def test_ok_csrf_variants_fail_closed(app, headers):
    from fastapi.testclient import TestClient
    victim = signed_in_client(app)
    raw = TestClient(app, base_url="https://testserver")
    raw.cookies = victim.cookies
    for path, body in [("/api/sessions", {"scenario_id": "MB01", "agent_role": "seller"}),
                       ("/api/auth/signout", None), ("/api/auth/signout-all", None)]:
        r = raw.post(path, json=body, headers=headers)
        assert r.status_code == 403 and r.json()["error"] == "csrf_failed", path
    assert victim.get("/api/auth/me").status_code == 200


@pytest.mark.parametrize("rid", ["abcdefgh\nX-Evil: 1", "abcdefgh\n", "a" * 65, "abc def ghi",
                                 "../../../x", "abcdefg", '"},{"event":"signin_ok"'])
def test_ok_request_id_injection_is_replaced(app, rid):
    try:
        r = anon_client(app).get("/api/health", headers={"X-Request-ID": rid})
    except Exception:  # the HTTP client itself refuses CR/LF in a header: also fine
        return
    out = r.headers["x-request-id"]
    assert out != rid and len(out) == 36


def test_ok_gzip_body_is_not_inflated(app):
    c = signed_in_client(app)
    gz = gzip.compress(json.dumps({"question": "hi " * 100_000}).encode())  # 300 KB -> a few hundred bytes
    r = c.post("/api/assist", content=gz, headers={"content-type": "application/json", "content-encoding": "gzip"})
    assert r.status_code in (400, 413, 422)


def test_ok_export_has_no_secrets_and_no_other_users_data(app, briefs):
    a = signed_in_client(app, email="alice@example.com")
    b = signed_in_client(app, email="bob@example.com")
    sid = a.post("/api/sessions", json={"scenario_id": "MB01", "agent_role": "seller", "agent_opens": True}
                 ).json()["session_id"]
    b.post("/api/sessions", json={"scenario_id": "MB02", "agent_role": "buyer", "agent_opens": True})
    r = a.get("/api/auth/export")
    body = r.json()
    assert [n["session_id"] for n in body["negotiations"]] == [sid]
    assert set(body) == {"user", "negotiations", "exported_at"}
    assert set(body["user"]) == {"id", "email", "display_name", "created_at"}
    db = sqlite3.connect(app.state.auth.s.db_path)
    stored_hash = db.execute("SELECT password_hash FROM users WHERE email='alice@example.com'").fetchone()[0]
    assert stored_hash not in r.text and "scrypt$" not in r.text and session_cookie(a) not in r.text
    assert "reservation" not in r.text and "bob@example.com" not in r.text
    limit = briefs.scenarios["MB01"].brief_for(Role.SELLER).reservation.reveal_to_policy()
    agent_text = [e["text"] for e in body["negotiations"][0]["transcript"] if e["speaker"] == "agent"]
    assert all(str(limit) not in t for t in agent_text)


def test_ok_lookalike_emails_neither_bypass_lockout_nor_sign_in(app):
    signed_in_client(app, email="victim@example.com")
    c = anon_client(app)
    for e in ["victim@example.com", "VICTIM@example.com", " victim@example.com ", "Victim@Example.COM ",
              "victim@EXAMPLE.com"]:
        assert c.post("/api/auth/signin", json={"email": e, "password": "wrong guess here"}).status_code == 401
    assert c.post("/api/auth/signin", json={"email": "victim@example.com", "password": PASSWORD}).status_code == 429
    for e in ["victim＠example.com", "victіm@example.com"]:  # fullwidth @, Cyrillic i
        assert c.post("/api/auth/signin", json={"email": e, "password": PASSWORD}).status_code in (401, 429)


def test_ok_password_policy_nfkc_edges(app):
    c = anon_client(app)

    def su(email, pw):
        return c.post("/api/auth/signup", json={"email": email, "display_name": "N", "password": pw})

    # Fullwidth forms NFKC-normalise to the email itself / its local part.
    assert su("victimname@example.com", "ＶＩＣＴＩＭＮＡＭＥ"
              "＠ＥＸＡＭＰＬＥ．ＣＯＭ").json()["error"] == "weak_password"
    # 10 raw characters that expand to 180 after NFKC: the limit applies after normalisation.
    assert su("e2@example.com", "ﷺ" * 10).json()["error"] == "weak_password"
    # 129 raw code points that compose to 65: accepted (length is counted after NFKC).
    assert su("e1@example.com", "é" * 64 + "z").status_code == 201
    assert c.post("/api/auth/signin", json={"email": "e1@example.com", "password": "é" * 64 + "z"}
                  ).status_code == 200  # the composed form signs in too
