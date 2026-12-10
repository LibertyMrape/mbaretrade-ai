"""Adversarial auth tests: fixation, cross-user access, CSRF, enumeration, injection, overlong and
Unicode input, secret leakage into bodies/logs, security headers. Mock LLM mode only."""

import json
import logging
import statistics
import time
import uuid

import pytest

from app.auth import AuthSettings
from tests.integration.auth_helpers import (
    PASSWORD,
    anon_client,
    make_app,
    session_cookie,
    signed_in_client,
)


@pytest.fixture
def app(briefs, tmp_path):
    return make_app(briefs, tmp_path)


def _new_session(c):
    r = c.post("/api/sessions", json={"scenario_id": "MB01", "agent_role": "seller", "agent_opens": True})
    assert r.status_code == 201
    return r.json()["session_id"]


# ---- session fixation ---------------------------------------------------------------------------

def test_attacker_planted_cookie_is_never_adopted(app):
    victim = anon_client(app)
    victim.cookies.set("mbt_session", "attacker-chosen-value-1234567890", domain="testserver.local", path="/api")
    r = victim.post("/api/auth/signup", json={"email": "victim@example.com", "display_name": "V", "password": PASSWORD})
    assert r.status_code == 201
    assert session_cookie(victim) != "attacker-chosen-value-1234567890"
    fixed = anon_client(app)
    fixed.cookies.set("mbt_session", "attacker-chosen-value-1234567890", domain="testserver.local", path="/api")
    assert fixed.get("/api/auth/me").status_code == 401


def test_signin_rotates_even_a_valid_presented_session(app):
    """Attacker signs in, plants their own valid cookie in the victim's browser; when the victim signs in
    the attacker's session must be revoked and the victim gets a fresh token."""
    attacker = signed_in_client(app, email="attacker@example.com")
    planted = session_cookie(attacker)
    signed_in_client(app, email="victim@example.com")
    victim = anon_client(app)
    victim.cookies.set("mbt_session", planted, domain="testserver.local", path="/api")
    victim.post("/api/auth/signin", json={"email": "victim@example.com", "password": PASSWORD})
    assert session_cookie(victim) != planted
    assert attacker.get("/api/auth/me").status_code == 401   # planted token is dead
    assert victim.get("/api/auth/me").json()["user"]["email"] == "victim@example.com"


# ---- cross-user access --------------------------------------------------------------------------

def test_user_a_cookie_cannot_touch_user_b_negotiation(app):
    a, b = signed_in_client(app), signed_in_client(app)
    sid = _new_session(b)
    unknown = uuid.uuid4().hex
    probes = [
        a.get(f"/api/sessions/{sid}"),
        a.post(f"/api/sessions/{sid}/messages", json={"message_id": "m1", "text": "I accept"}),
        a.post("/api/assist", json={"question": "where do I stand?", "session_id": sid}),
    ]
    controls = [
        a.get(f"/api/sessions/{unknown}"),
        a.post(f"/api/sessions/{unknown}/messages", json={"message_id": "m1", "text": "I accept"}),
        a.post("/api/assist", json={"question": "where do I stand?", "session_id": unknown}),
    ]
    for r, ctrl in zip(probes, controls, strict=True):
        assert r.status_code == 404 and r.json() == {"error": "session_not_found", "detail": "Unknown session."}
        assert r.json() == ctrl.json()   # indistinguishable from a non-existent id
    v = b.get(f"/api/sessions/{sid}").json()
    assert v["status"] == "active" and all(e["message_id"] != "m1" for e in v["transcript"])
    assert sid not in json.dumps(a.get("/api/auth/export").json())


# ---- CSRF ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("method,path,body", [
    ("POST", "/api/sessions", {"scenario_id": "MB01", "agent_role": "seller"}),
    ("POST", "/api/auth/signout", None),
    ("POST", "/api/auth/signout-all", None),
    ("POST", "/api/auth/password", {"current_password": PASSWORD, "new_password": "something else entirely"}),
    ("POST", "/api/auth/delete-account", {"password": PASSWORD}),
    ("POST", "/api/assist", {"question": "hi"}),
])
@pytest.mark.parametrize("headers", [{"X-MBT-CSRF": None}, {"X-MBT-CSRF": "0"}, {"X-MBT-CSRF": "true"},
                                     {"Origin": "https://evil.example"}, {"Origin": "null"},
                                     {"Origin": "http://localhost:3000.evil.example"}])
def test_csrf_blocked(app, method, path, body, headers):
    c = signed_in_client(app)
    for k, v in headers.items():
        if v is None:
            c.headers.pop(k, None)
        else:
            c.headers[k] = v
    r = c.request(method, path, json=body)
    assert r.status_code == 403 and r.json()["error"] == "csrf_failed"
    c.headers.update({"X-MBT-CSRF": "1"})
    c.headers.pop("Origin", None)
    assert c.get("/api/auth/me").status_code == 200   # nothing was revoked or deleted


def test_csrf_on_signin_and_signup_too(app):
    c = anon_client(app)
    c.headers.pop("X-MBT-CSRF")
    assert c.post("/api/auth/signup", json={"email": "x@example.com", "display_name": "X",
                                            "password": PASSWORD}).status_code == 403
    assert c.post("/api/auth/signin", json={"email": "x@example.com", "password": PASSWORD}).status_code == 403


def test_allowed_origin_passes(app):
    c = signed_in_client(app)
    c.headers["Origin"] = "http://localhost:3000"
    assert c.post("/api/sessions", json={"scenario_id": "MB01", "agent_role": "seller"}).status_code == 201


def test_cors_preflight_refuses_foreign_origin_and_never_wildcards(app):
    c = anon_client(app)
    bad = c.options("/api/sessions", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST",
                                              "Access-Control-Request-Headers": "x-mbt-csrf,content-type"})
    assert bad.headers.get("access-control-allow-origin") is None
    ok = c.options("/api/sessions", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST",
                                             "Access-Control-Request-Headers": "x-mbt-csrf,content-type"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert ok.headers["access-control-allow-credentials"] == "true"
    assert "x-mbt-csrf" in ok.headers["access-control-allow-headers"].lower()


def test_wildcard_cors_origin_is_dropped(briefs, tmp_path, monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "*")
    app = make_app(briefs, tmp_path)
    assert "*" not in app.state.cors_origins
    r = anon_client(app).options("/api/health", headers={"Origin": "https://evil.example",
                                                         "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") is None


# ---- user enumeration ---------------------------------------------------------------------------

def test_unknown_email_and_wrong_password_are_identical(app):
    signed_in_client(app, email="real@example.com")
    c = anon_client(app)
    a = c.post("/api/auth/signin", json={"email": "real@example.com", "password": "not the password!"})
    b = c.post("/api/auth/signin", json={"email": "ghost@example.com", "password": "not the password!"})
    d = c.post("/api/auth/signin", json={"email": "not even an email", "password": "not the password!"})
    assert a.status_code == b.status_code == d.status_code == 401
    assert a.content == b.content == d.content
    strip = {"x-request-id", "content-length", "date"}
    assert {k: v for k, v in a.headers.items() if k not in strip} == \
        {k: v for k, v in b.headers.items() if k not in strip}


def test_lockout_does_not_reveal_whether_email_exists(app):
    signed_in_client(app, email="real@example.com")
    for email in ("real@example.com", "ghost@example.com"):
        c = anon_client(app)
        for _ in range(5):
            c.post("/api/auth/signin", json={"email": email, "password": "wrong wrong wrong"})
    r1 = anon_client(app).post("/api/auth/signin", json={"email": "real@example.com", "password": "x" * 12})
    r2 = anon_client(app).post("/api/auth/signin", json={"email": "ghost@example.com", "password": "x" * 12})
    assert r1.status_code == r2.status_code == 429 and r1.json() == r2.json()


def test_signin_timing_sanity_with_production_hasher(briefs, tmp_path):
    """Loose check with the real scrypt parameters: an unknown email still pays for a full hash."""
    app = make_app(briefs, tmp_path, hasher=AuthSettings().hasher, ip_max_failures=1000,
                   account_max_failures=1000)
    signed_in_client(app, email="real@example.com")
    c = anon_client(app)

    def timed(email):
        t = time.perf_counter()
        c.post("/api/auth/signin", json={"email": email, "password": "wrong wrong wrong"})
        return time.perf_counter() - t

    timed("ghost@example.com")  # warm the dummy hash
    known = statistics.median(timed("real@example.com") for _ in range(3))
    unknown = statistics.median(timed(f"ghost{i}@example.com") for i in range(3))
    assert 0.5 < unknown / known < 2.0, (known, unknown)


# ---- injection / overlong / unicode -------------------------------------------------------------

@pytest.mark.parametrize("email", ["a@b.co' OR '1'='1", "x@y.co; DROP TABLE users;--", "admin@example.com\x00x",
                                   "<script>alert(1)</script>@x.co", "a@b.co\r\nSet-Cookie: x=y"])
def test_injection_in_email_is_rejected_without_reflection(app, email):
    c = anon_client(app)
    r = c.post("/api/auth/signup", json={"email": email, "display_name": "X", "password": PASSWORD})
    assert r.status_code == 422 and r.json() == {"error": "invalid_request", "detail": "invalid fields: email"}
    r = c.post("/api/auth/signin", json={"email": email, "password": PASSWORD})
    assert r.status_code == 401 and "script" not in r.text and "DROP" not in r.text
    assert signed_in_client(app).get("/api/auth/me").status_code == 200   # tables still there


@pytest.mark.parametrize("name", ["Robert'); DROP TABLE users;--", "<img src=x onerror=alert(1)>", "${jndi:x}"])
def test_hostile_display_names_are_stored_as_inert_data(app, name):
    c = signed_in_client(app, name=name)
    assert c.get("/api/auth/me").json()["user"]["display_name"] == name
    assert c.headers.get("content-type") is None or "html" not in c.headers["content-type"]


@pytest.mark.parametrize("name", ["Ten‮dai", "a\x00b", "x" * 61, "line\nbreak"])
def test_bad_display_names(app, name):
    r = anon_client(app).post("/api/auth/signup", json={"email": "n@example.com", "display_name": name,
                                                        "password": PASSWORD})
    assert r.status_code == 422 and r.json()["detail"] == "invalid fields: display_name"


@pytest.mark.parametrize("field,size", [("email", 10_000), ("password", 5_000), ("display_name", 5_000)])
def test_overlong_inputs_are_bounded(app, field, size):
    body = {"email": "long@example.com", "display_name": "L", "password": PASSWORD}
    body[field] = "a" * size
    t = time.perf_counter()
    r = anon_client(app).post("/api/auth/signup", json=body)
    assert r.status_code == 422 and time.perf_counter() - t < 5
    assert "a" * 50 not in r.text


def test_overlong_signin_password_costs_no_extra_and_fails(app):
    signed_in_client(app, email="long@example.com")
    r = anon_client(app).post("/api/auth/signin", json={"email": "long@example.com", "password": "p" * 1024})
    assert r.status_code == 401
    r = anon_client(app).post("/api/auth/signin", json={"email": "long@example.com", "password": "p" * 1025})
    assert r.status_code == 422


@pytest.mark.parametrize("password", ["\U0001f33d\U0001f954 mbare musika \U0001f69a",
                                      "مرحبا بكم يا صديق",
                                      "密码很长很长很长很长很长",  # 12 chars
                                      "café au lait sans sucre"])
def test_unicode_passwords_round_trip(app, password):
    c = signed_in_client(app, email="uni@example.com", password=password)
    c.post("/api/auth/signout")
    assert c.post("/api/auth/signin", json={"email": "uni@example.com", "password": password}).status_code == 200


def test_unicode_password_nfkc_equivalent_forms_match(app):
    composed = "café au lait sans sucre"
    decomposed = "café au lait sans sucre"
    signed_in_client(app, email="nfkc@example.com", password=composed)
    r = anon_client(app).post("/api/auth/signin", json={"email": "nfkc@example.com", "password": decomposed})
    assert r.status_code == 200


# ---- secrets never leak -------------------------------------------------------------------------

def test_token_and_password_never_in_bodies_or_logs(app, caplog):
    secret_pw = "Zebra-Unique-Passphrase-7781"
    with caplog.at_level(logging.DEBUG):
        c = anon_client(app)
        bodies = [c.post("/api/auth/signup", json={"email": "leak@example.com", "display_name": "L",
                                                   "password": secret_pw})]
        token = session_cookie(c)
        bodies += [c.get("/api/auth/me"), c.post("/api/sessions", json={"scenario_id": "MB01", "agent_role": "seller"}),
                   c.get("/api/auth/export"),
                   c.post("/api/auth/password", json={"current_password": "wrong-" + secret_pw,
                                                      "new_password": secret_pw + "-new"}),
                   c.post("/api/auth/password", json={"current_password": secret_pw,
                                                      "new_password": secret_pw + "-new"})]
        token2 = session_cookie(c)
        bodies += [c.post("/api/auth/signout"),
                   c.post("/api/auth/signin", json={"email": "leak@example.com", "password": "bad-" + secret_pw}),
                   c.post("/api/auth/signup", json={"email": "leak@example.com", "display_name": "L",
                                                    "password": "short"}),
                   c.post("/api/auth/signin", json={"email": "leak@example.com", "password": secret_pw + "-new"}),
                   c.post("/api/auth/delete-account", json={"password": secret_pw + "-new"})]
    assert token and token2 and token != token2
    log_text = "\n".join(r.getMessage() for r in caplog.records)
    for r in bodies:
        for s in (token, token2, secret_pw):
            assert s not in r.text
    for s in (token, token2, secret_pw, "leak@example.com"):
        assert s not in log_text
    assert "scrypt$" not in log_text
    audit = [json.loads(r.getMessage()) for r in caplog.records if r.name == "mbaretrade.audit"]
    assert {e["event"] for e in audit} >= {"signup", "signin_fail", "signin_ok", "signout", "password_changed",
                                           "account_deleted"}
    for e in audit:
        assert set(e) <= {"ts", "event", "request_id", "user_id", "email_id", "ip"}


def test_db_holds_only_token_hashes(app):
    c = signed_in_client(app)
    token = session_cookie(c)
    raw = app.state.auth.store.path.read_bytes()
    assert token.encode() not in raw and PASSWORD.encode() not in raw


# ---- security headers ---------------------------------------------------------------------------

EXPECTED_HEADERS = {
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "x-frame-options": "DENY",
    "content-security-policy": "default-src 'none'; frame-ancestors 'none'",
}


def test_security_headers_on_every_kind_of_response(app):
    c = signed_in_client(app)
    anon = anon_client(app)
    responses = [
        c.get("/api/health"), c.get("/api/auth/me"), anon.get("/api/auth/me"), c.get("/api/nope"),
        c.post("/api/sessions", json={"scenario_id": "P99", "agent_role": "seller"}),
        c.post("/api/sessions", json={"bad": 1}), c.get("/api/auth/export"),
        anon.post("/api/auth/signout"), c.put("/api/sessions", json={}),
        anon.options("/api/health", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"}),
    ]
    for r in responses:
        for k, v in EXPECTED_HEADERS.items():
            assert r.headers.get(k) == v, (r.request.url, r.status_code, k)
