"""/api/auth/* contract tests (docs/api-contracts.md, "Authentication (v1.1)" + "Amendment v1.2").
Mock LLM mode; a cheap scrypt hasher is injected (production parameters: tests/unit/auth)."""

import hashlib
import hmac
import json
import logging
import re
import uuid

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.auth.policy import MAX_PASSWORD
from tests.integration.auth_helpers import (
    BASE_URL,
    PASSWORD,
    FakeClock,
    anon_client,
    auth_settings,
    make_app,
    session_cookie,
    signed_in_client,
)

USER_KEYS = {"id", "email", "display_name", "created_at"}
ISO = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")


def _signup(c, email="tendai@example.com", password=PASSWORD, name="Tendai"):
    return c.post("/api/auth/signup", json={"email": email, "display_name": name, "password": password})


def _new_session(c, sid="MB01"):
    return c.post("/api/sessions", json={"scenario_id": sid, "agent_role": "seller", "agent_opens": True})


# ---- sign-up / sign-in / me / sign-out ---------------------------------------------------------

def test_signup_sets_hardened_cookie_and_returns_user(auth_app):
    c = anon_client(auth_app)
    r = _signup(c, email="  Tendai@Example.COM ")
    assert r.status_code == 201
    user = r.json()["user"]
    assert set(r.json()) == {"user"} and set(user) == USER_KEYS
    assert user["email"] == "tendai@example.com" and ISO.match(user["created_at"])
    cookie = r.headers["set-cookie"]
    for attr in ["mbt_session=", "HttpOnly", "Path=/api", "Secure"]:
        assert attr in cookie
    assert "samesite=strict" in cookie.lower()
    assert "Domain" not in cookie


def test_cookie_secure_can_be_disabled_for_plain_http_dev(briefs, tmp_path):
    app = make_app(briefs, tmp_path, cookie_secure=False)
    r = _signup(anon_client(app))
    assert "Secure" not in r.headers["set-cookie"]


def test_me_reports_session_expiries(briefs, tmp_path):
    clock = FakeClock()
    c = signed_in_client(make_app(briefs, tmp_path, clock=clock))
    clock.advance(100)
    body = c.get("/api/auth/me").json()
    assert set(body) == {"user", "session"} and set(body["user"]) == USER_KEYS
    assert set(body["session"]) == {"expires_at", "idle_expires_at"}
    assert ISO.match(body["session"]["expires_at"]) and ISO.match(body["session"]["idle_expires_at"])
    assert body["session"]["idle_expires_at"] < body["session"]["expires_at"]


def test_signin_success_and_failure_shapes(auth_app):
    c = anon_client(auth_app)
    _signup(c)
    c.cookies.clear()
    r = c.post("/api/auth/signin", json={"email": "TENDAI@example.com", "password": PASSWORD})
    assert r.status_code == 200 and set(r.json()["user"]) == USER_KEYS and session_cookie(c)
    r = c.post("/api/auth/signin", json={"email": "tendai@example.com", "password": "wrong password here"})
    assert r.status_code == 401
    assert r.json() == {"error": "invalid_credentials", "detail": "Email or password is incorrect."}


def test_signout_revokes_and_clears_cookie_and_is_idempotent(client):
    token = session_cookie(client)
    r = client.post("/api/auth/signout")
    assert r.status_code == 204 and r.content == b""
    assert "mbt_session=" in r.headers["set-cookie"] and "Max-Age=0" in r.headers["set-cookie"]
    assert client.get("/api/auth/me").json()["error"] == "unauthenticated"
    client.cookies.set("mbt_session", token, domain="testserver.local", path="/api")
    assert client.get("/api/auth/me").json()["error"] == "unauthenticated"   # server-side revoked
    assert client.post("/api/auth/signout").status_code == 204                # already signed out


def test_signout_all_ends_every_device(auth_app):
    a = signed_in_client(auth_app, email="multi@example.com")
    b = anon_client(auth_app)
    assert b.post("/api/auth/signin", json={"email": "multi@example.com", "password": PASSWORD}).status_code == 200
    assert a.post("/api/auth/signout-all").status_code == 204
    assert a.get("/api/auth/me").status_code == 401
    assert b.get("/api/auth/me").status_code == 401


def test_password_change_rotates_cookie(auth_app):
    a = signed_in_client(auth_app, email="pw@example.com")
    other = anon_client(auth_app)
    other.post("/api/auth/signin", json={"email": "pw@example.com", "password": PASSWORD})
    old = session_cookie(a)
    r = a.post("/api/auth/password", json={"current_password": PASSWORD, "new_password": "brand new passphrase"})
    assert r.status_code == 204 and session_cookie(a) != old
    assert a.get("/api/auth/me").status_code == 200
    assert other.get("/api/auth/me").status_code == 401
    r = a.post("/api/auth/password", json={"current_password": "not it at all", "new_password": "x" * 20})
    assert r.status_code == 401 and r.json()["error"] == "invalid_credentials"
    r = a.post("/api/auth/password", json={"current_password": "brand new passphrase", "new_password": "short"})
    assert r.status_code == 422 and r.json()["error"] == "weak_password"


@pytest.mark.parametrize("length,status", [(11, 422), (12, 201), (MAX_PASSWORD, 201), (MAX_PASSWORD + 1, 422)])
def test_signup_password_length_boundaries(auth_app, length, status):
    r = _signup(anon_client(auth_app), email=f"len{length}@example.com", password=("tq7#Zx9!" * 20)[:length])
    assert r.status_code == status
    if status == 422:
        assert r.json()["error"] == "weak_password" and set(r.json()) == {"error", "detail"}


@pytest.mark.parametrize("password", ["password1234", "tendai-is-my-name"])
def test_signup_common_or_email_password_rejected(auth_app, password):
    r = _signup(anon_client(auth_app), password=password)
    assert r.status_code == 422 and r.json()["error"] == "weak_password"


def test_email_taken_409(auth_app):
    _signup(anon_client(auth_app))
    r = _signup(anon_client(auth_app), email="TENDAI@example.com")
    assert r.status_code == 409 and r.json()["error"] == "email_taken"


def test_signup_disabled(briefs, tmp_path):
    r = _signup(anon_client(make_app(briefs, tmp_path, allow_signup=False)))
    assert r.status_code == 403 and r.json()["error"] == "signup_disabled"


@pytest.mark.parametrize("body", [{}, {"email": "a@b.co"}, {"email": "a@b.co", "password": "x" * 20, "admin": True},
                                  {"email": "a@b.co", "display_name": "", "password": "y" * 20},
                                  {"email": "not-an-email", "display_name": "A", "password": "y" * 20}])
def test_signup_invalid_422(auth_app, body):
    r = anon_client(auth_app).post("/api/auth/signup", json=body)
    assert r.status_code == 422 and r.json()["error"] == "invalid_request"


# ---- private routes, expiry, 429 ---------------------------------------------------------------

@pytest.mark.parametrize("method,path", [("GET", "/api/scenarios"), ("GET", "/api/metrics"),
                                         ("GET", "/api/auth/me"), ("GET", "/api/auth/export"),
                                         ("POST", "/api/sessions"), ("GET", "/api/sessions/abc"),
                                         ("POST", "/api/sessions/abc/messages"), ("POST", "/api/assist"),
                                         ("POST", "/api/auth/signout-all"), ("POST", "/api/auth/password"),
                                         ("POST", "/api/auth/delete-account")])
def test_private_routes_need_a_session(auth_app, method, path):
    r = anon_client(auth_app).request(method, path, json={})
    assert r.status_code == 401
    assert r.json() == {"error": "unauthenticated", "detail": "Sign in required."}


def test_health_is_public(auth_app):
    assert TestClient(auth_app).get("/api/health").json() == {"ok": True, "mode": "mock"}


@pytest.mark.parametrize("offset,status", [(15 * 60 - 1, 200), (15 * 60, 401)])
def test_idle_expiry_over_http(briefs, tmp_path, offset, status):
    clock = FakeClock()
    c = signed_in_client(make_app(briefs, tmp_path, clock=clock))
    clock.advance(offset)
    r = c.get("/api/auth/me")
    assert r.status_code == status
    if status == 401:
        assert r.json()["error"] == "session_expired"


def test_lockout_429_carries_retry_after(auth_app):
    c = anon_client(auth_app)
    _signup(c)
    for _ in range(5):
        c.post("/api/auth/signin", json={"email": "tendai@example.com", "password": "wrong password!!"})
    r = c.post("/api/auth/signin", json={"email": "tendai@example.com", "password": PASSWORD})
    assert r.status_code == 429 and r.json()["error"] == "too_many_attempts"
    assert int(r.headers["Retry-After"]) == 15 * 60


# ---- v1.2: per-user quota ---------------------------------------------------------------------

def test_per_user_quota_5_active_sessions(auth_app):
    a = signed_in_client(auth_app)
    ids = []
    for _ in range(5):
        r = _new_session(a)
        assert r.status_code == 201
        ids.append(r.json()["session_id"])
    r = _new_session(a)
    assert r.status_code == 429 and r.json()["error"] == "too_many_sessions" and "Retry-After" in r.headers
    b = signed_in_client(auth_app)          # other users are unaffected
    assert _new_session(b).status_code == 201
    a.post(f"/api/sessions/{ids[0]}/messages", json={"message_id": uuid.uuid4().hex, "text": "I accept"})
    assert a.get(f"/api/sessions/{ids[0]}").json()["status"] != "active"
    assert _new_session(a).status_code == 201   # a closed negotiation frees a slot


# ---- v1.2: export and delete-account ----------------------------------------------------------

def test_export_contains_only_own_public_data(auth_app, briefs):
    a, b = signed_in_client(auth_app), signed_in_client(auth_app)
    mine = _new_session(a).json()["session_id"]
    _new_session(b)
    r = a.get("/api/auth/export")
    assert r.status_code == 200
    assert r.headers["content-disposition"].startswith("attachment")
    body = r.json()
    assert set(body) == {"user", "negotiations", "exported_at"} and ISO.match(body["exported_at"])
    assert body["user"] == a.user and [n["session_id"] for n in body["negotiations"]] == [mine]
    text = r.text
    for forbidden in ["password", "scrypt$", "hash", "token", "limit", "max_qty", "story", "reservation",
                      session_cookie(a)]:
        assert forbidden not in text
    for role in ("buyer", "seller"):
        limit = str(briefs.scenarios["MB01"].brief_for(__import__("app.domain.trading.brief", fromlist=["Role"])
                                                      .Role(role)).reservation.reveal_to_policy())
        assert f'"{limit}"' not in text.replace(json.dumps(body["negotiations"][0]["current_offers"]), "")


def test_delete_account(auth_app):
    a = signed_in_client(auth_app, email="gone@example.com")
    sid = _new_session(a).json()["session_id"]
    second = anon_client(auth_app)
    second.post("/api/auth/signin", json={"email": "gone@example.com", "password": PASSWORD})
    r = a.post("/api/auth/delete-account", json={"password": "not my password"})
    assert r.status_code == 401 and r.json()["error"] == "invalid_credentials"
    assert a.get("/api/auth/me").status_code == 200
    r = a.post("/api/auth/delete-account", json={"password": PASSWORD})
    assert r.status_code == 204 and "Max-Age=0" in r.headers["set-cookie"]
    assert second.get("/api/auth/me").status_code == 401
    assert auth_app.state.store.owned_by(a.user["id"]) == []
    assert sid not in [s.id for s in auth_app.state.store._sessions.values()]
    r = anon_client(auth_app).post("/api/auth/signin", json={"email": "gone@example.com", "password": PASSWORD})
    assert r.status_code == 401
    again = signed_in_client(auth_app, email="gone@example.com")   # the email is free again
    assert again.user["id"] != a.user["id"]


def test_delete_account_audited(auth_app, caplog):
    a = signed_in_client(auth_app)
    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        a.post("/api/auth/delete-account", json={"password": PASSWORD})
    events = [json.loads(r.message) for r in caplog.records if r.name == "mbaretrade.audit"]
    assert any(e["event"] == "account_deleted" and e["user_id"] == a.user["id"] for e in events)


# ---- v1.2: body cap ---------------------------------------------------------------------------

def _body_of(size: int) -> bytes:
    prefix, suffix = b'{"question": "', b'"}'
    return prefix + b"a" * (size - len(prefix) - len(suffix)) + suffix


@pytest.mark.parametrize("size,capped", [(64 * 1024 - 1, False), (64 * 1024, False), (64 * 1024 + 1, True)])
def test_body_cap_boundaries(client, size, capped):
    body = _body_of(size)
    assert len(body) == size
    r = client.post("/api/assist", content=body, headers={"content-type": "application/json"})
    if capped:
        assert r.status_code == 413 and r.json() == {"error": "payload_too_large",
                                                     "detail": "Request body is too large."}
    else:
        assert r.json()["error"] != "payload_too_large"   # reaches the route (question cap -> 413 message_too_long)


def test_body_cap_without_content_length(client):
    def chunks():
        for _ in range(65):
            yield b"a" * 1024
    r = client.post("/api/assist", content=chunks(), headers={"content-type": "application/json"})
    assert r.status_code == 413 and r.json()["error"] == "payload_too_large"


def test_body_cap_applies_before_auth_and_on_public_routes(auth_app):
    big = b'{"email":"' + b"a" * 70_000 + b'"}'
    r = anon_client(auth_app).post("/api/auth/signin", content=big, headers={"content-type": "application/json"})
    assert r.status_code == 413 and r.json()["error"] == "payload_too_large"
    assert r.headers["x-content-type-options"] == "nosniff" and "x-request-id" in r.headers


def test_body_cap_lying_content_length(client):
    r = client.post("/api/assist", content=b"{}", headers={"content-type": "application/json",
                                                           "content-length": "999999"})
    assert r.status_code == 413


# ---- v1.2: docs, metrics ---------------------------------------------------------------------

def test_docs_off_by_default_and_on_with_flag(briefs, tmp_path, monkeypatch):
    monkeypatch.delenv("API_DOCS_ENABLED", raising=False)
    c = signed_in_client(make_app(briefs, tmp_path))
    assert c.get("/api/docs").status_code == 404 and c.get("/api/openapi.json").status_code == 404
    on = create_app(briefs, provider_factory=lambda: None, auth_settings=auth_settings(tmp_path / "x"),
                    docs_enabled=True)
    assert TestClient(on).get("/api/openapi.json").status_code == 200
    monkeypatch.setenv("API_DOCS_ENABLED", "1")
    env_on = create_app(briefs, provider_factory=lambda: None, auth_settings=auth_settings(tmp_path / "y"))
    assert TestClient(env_on).get("/api/docs").status_code == 200


def test_metrics_requires_auth(auth_app, client):
    assert anon_client(auth_app).get("/api/metrics").status_code == 401
    assert client.get("/api/metrics").status_code == 200


# ---- v1.2: correlation id ---------------------------------------------------------------------

@pytest.mark.parametrize("incoming,reused", [
    ("abcd-123", True),                  # 8 chars
    ("a" * 64, True),                    # 64 chars
    ("abc-123", False),                  # 7
    ("a" * 65, False),                   # 65
    ("abcd_1234", False),                # underscore not allowed
    ("abcd 1234", False),
    ("<script>x</script>", False),
    ("abcd\u00e91234", False),
])
def test_request_id_validation(auth_app, incoming, reused):
    c = TestClient(auth_app, base_url=BASE_URL)
    try:
        r = c.get("/api/health", headers={"X-Request-ID": incoming})
    except UnicodeEncodeError:
        r = c.get("/api/health", headers={"X-Request-ID": incoming.encode("utf-8")})
    rid = r.headers["x-request-id"]
    assert (rid == incoming) is reused
    assert re.fullmatch(r"[A-Za-z0-9-]{8,64}", rid)


def test_request_id_on_every_response_and_unique(auth_app):
    c = anon_client(auth_app)
    responses = [c.get("/api/health"), c.get("/api/scenarios"), c.post("/api/auth/signin", json={}),
                 c.get("/api/nope"), c.options("/api/health", headers={"Origin": "http://localhost:3000",
                                                                       "Access-Control-Request-Method": "GET"})]
    ids = [r.headers.get("x-request-id") for r in responses]
    assert all(ids) and len(set(ids)) == len(ids)


def test_request_id_in_every_audit_line(auth_app, caplog):
    c = anon_client(auth_app)
    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        r1 = _signup(c, email="rid@example.com")
        r2 = c.post("/api/auth/signin", json={"email": "rid@example.com", "password": "wrong one entirely"},
                    headers={"X-Request-ID": "trace-0001-abcd"})
        c.post("/api/auth/signout")
    lines = [json.loads(r.message) for r in caplog.records if r.name == "mbaretrade.audit"]
    assert len(lines) == 3 and all(line.get("request_id") for line in lines)
    assert lines[0]["request_id"] == r1.headers["x-request-id"]
    assert lines[1]["request_id"] == "trace-0001-abcd" == r2.headers["x-request-id"]


# ---- v1.2: peppered audit email id ------------------------------------------------------------

def test_audit_email_id_is_hmac_with_pepper(briefs, tmp_path, caplog):
    app = make_app(briefs, tmp_path, audit_pepper="unit-test-pepper")
    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        anon_client(app).post("/api/auth/signin", json={"email": "Nobody@Example.com", "password": "x" * 14})
    line = next(json.loads(r.message) for r in caplog.records if r.name == "mbaretrade.audit")
    expected = hmac.new(b"unit-test-pepper", b"nobody@example.com", hashlib.sha256).hexdigest()[:16]
    assert line["event"] == "signin_fail" and line["email_id"] == expected
    assert hashlib.sha256(b"nobody@example.com").hexdigest()[:12] not in json.dumps(line)
    assert "nobody" not in json.dumps(line).lower()


def test_missing_pepper_warns_and_is_random(briefs, tmp_path, caplog):
    with caplog.at_level(logging.WARNING, logger="mbaretrade.auth"):
        a = make_app(briefs, tmp_path / "a")
        b = make_app(briefs, tmp_path / "b")
    assert any("AUTH_AUDIT_PEPPER" in r.message for r in caplog.records)
    assert a.state.auth.audit._pepper != b.state.auth.audit._pepper


# ---- v1.2: every route except the allow-list needs auth ---------------------------------------

# Contract v1.1 also requires sign-out to succeed when already signed out, so it is public too.
ALLOW_UNAUTHENTICATED = {("GET", "/api/health"), ("POST", "/api/auth/signup"), ("POST", "/api/auth/signin"),
                         ("POST", "/api/auth/signout")}


def _walk(routes, prefix=""):
    """Flatten app.routes, including FastAPI's included-router wrappers."""
    for route in routes:
        if hasattr(route, "original_router"):   # FastAPI >= 0.13x wraps include_router()
            yield from _walk(route.original_router.routes, prefix + route.include_context.prefix)
        else:
            assert isinstance(route, APIRoute), f"non-API route exposed: {getattr(route, 'path', route)}"
            yield prefix, route


def test_route_walk_every_non_allowlisted_route_requires_auth(auth_app):
    c = anon_client(auth_app, raise_server_exceptions=False)
    seen = set()
    for prefix, route in _walk(auth_app.routes):
        full = prefix + route.path
        path = re.sub(r"\{[^}]+\}", "x" * 32, full)
        for method in route.methods:
            seen.add((method, full))
            r = c.request(method, path, json={})
            if (method, full) in ALLOW_UNAUTHENTICATED:
                continue
            assert r.status_code == 401 and r.json()["error"] == "unauthenticated", (method, full)
    assert seen >= ALLOW_UNAUTHENTICATED
    assert len(seen) >= 15   # guard against the walk silently covering nothing
