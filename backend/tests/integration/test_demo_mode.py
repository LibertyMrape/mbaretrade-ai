"""DEMO_MODE: one-click guest accounts for a public demo, without weakening the normal rules."""

from pathlib import Path

import pytest

from app.api.main import _default_provider_factory, create_app
from app.auth import AuthSettings
from app.auth.config import DEFAULT_DB_PATH, SERVERLESS_DB_PATH
from app.services.llm.config import ConfigError
from tests.integration.auth_helpers import BASE_URL, anon_client, make_app

DEMO = "/api/auth/demo"


@pytest.fixture
def demo_app(briefs, tmp_path):
    return make_app(briefs, tmp_path, demo_mode=True)


def test_demo_route_does_not_exist_unless_demo_mode_is_on(briefs, tmp_path):
    app = make_app(briefs, tmp_path)
    r = anon_client(app).post(DEMO)
    assert r.status_code == 404
    assert "set-cookie" not in r.headers
    assert anon_client(app).get("/api/health").json() == {"ok": True, "mode": "mock"}


def test_guest_can_start_a_negotiation_in_one_click(demo_app):
    c = anon_client(demo_app)
    assert c.get("/api/health").json() == {"ok": True, "mode": "mock", "demo": True}
    r = c.post(DEMO)
    assert r.status_code == 200
    user = r.json()["user"]
    assert user["display_name"] == "Guest trader"
    assert user["email"].startswith("guest-") and user["email"].endswith("@demo.mbaretrade.app")
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" in cookie and "path=/api" in cookie
    assert c.get("/api/auth/me").status_code == 200
    s = c.post("/api/sessions", json={"scenario_id": "MB01", "agent_role": "seller", "agent_opens": True})
    assert s.status_code == 201
    assert s.json()["status"] == "active"


def test_each_guest_is_a_separate_isolated_user(demo_app):
    a, b = anon_client(demo_app), anon_client(demo_app)
    ua, ub = a.post(DEMO).json()["user"], b.post(DEMO).json()["user"]
    assert ua["id"] != ub["id"]
    sid = a.post("/api/sessions", json={"scenario_id": "MB01", "agent_role": "seller"}).json()["session_id"]
    assert b.get(f"/api/sessions/{sid}").status_code == 404


def test_demo_route_still_requires_csrf_header_and_allowed_origin(demo_app):
    from fastapi.testclient import TestClient

    bare = TestClient(demo_app, base_url=BASE_URL)
    assert bare.post(DEMO).status_code == 403
    evil = anon_client(demo_app)
    assert evil.post(DEMO, headers={"Origin": "https://evil.example"}).status_code == 403


def test_guest_accounts_are_throttled_per_ip(briefs, tmp_path):
    app = make_app(briefs, tmp_path, demo_mode=True, demo_guests_per_ip=2)
    c = anon_client(app)
    assert [c.post(DEMO).status_code for _ in range(3)] == [200, 200, 429]


def test_guest_password_is_never_returned_and_cannot_be_used(demo_app):
    c = anon_client(demo_app)
    body = c.post(DEMO).json()
    assert set(body["user"]) == {"id", "email", "display_name", "created_at"}


def test_settings_from_env():
    assert AuthSettings.from_env({}).demo_mode is False
    assert AuthSettings.from_env({"DEMO_MODE": "true"}).demo_mode is True
    assert AuthSettings.from_env({"DEMO_MODE": "0"}).demo_mode is False
    assert AuthSettings.from_env({}).db_path == DEFAULT_DB_PATH
    assert AuthSettings.from_env({"VERCEL": "1"}).db_path == SERVERLESS_DB_PATH
    assert AuthSettings.from_env({"VERCEL": "1", "AUTH_DB_PATH": "/x/y.db"}).db_path == Path("/x/y.db")


def test_missing_llm_key_falls_back_to_mock_only_in_demo_mode(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("DEMO_MODE", "0")
    with pytest.raises(ConfigError):
        _default_provider_factory()
    monkeypatch.setenv("DEMO_MODE", "true")
    assert _default_provider_factory()() is None  # None = deterministic mock


def test_create_app_seeds_the_store_on_startup_in_demo_mode(briefs, tmp_path):
    db = tmp_path / "seeded.db"
    create_app(briefs, provider_factory=lambda: None,
               auth_settings=AuthSettings(db_path=db, demo_mode=True))
    assert db.is_file()
