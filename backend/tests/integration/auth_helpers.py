"""Shared helpers for tests that call the authenticated API (contract v1.1).

Other suites can reuse these: ``from tests.integration.auth_helpers import make_app, signed_in_client``.
A cheap scrypt hasher is injected for speed (code-only knob; production parameters are tested in
tests/unit/auth/test_passwords.py). Clients use an https base URL so the ``Secure`` cookie is sent.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.main import create_app
from app.api.ratelimit import RateLimitConfig
from app.auth import AuthSettings, PasswordHasher

FAST_HASHER = PasswordHasher(n=2**10, r=8, p=1)
PASSWORD = "correct horse battery staple"
BASE_URL = "https://testserver"
CSRF = {"X-MBT-CSRF": "1"}


class FakeClock:
    def __init__(self, start: float = 1_800_000_000.0) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


def auth_settings(db_dir: Path, **overrides) -> AuthSettings:
    kw = {"db_path": Path(db_dir) / "auth.db", "hasher": FAST_HASHER}
    kw.update(overrides)
    return AuthSettings(**kw)


def make_app(briefs, db_dir: Path, provider_factory=None, rate_limits: RateLimitConfig | None = None, **overrides):
    return create_app(briefs, provider_factory=provider_factory or (lambda: None),
                      auth_settings=auth_settings(db_dir, **overrides),
                      rate_limits=rate_limits if rate_limits is not None else RateLimitConfig())


def anon_client(app, **kw) -> TestClient:
    """No session, but sends the CSRF header like the real frontend does."""
    c = TestClient(app, base_url=BASE_URL, **kw)
    c.headers.update(CSRF)
    return c


def signed_in_client(app, email: str | None = None, password: str = PASSWORD, name: str = "Test User",
                     **kw) -> TestClient:
    c = anon_client(app, **kw)
    email = email or f"user-{uuid.uuid4().hex[:10]}@example.com"
    r = c.post("/api/auth/signup", json={"email": email, "display_name": name, "password": password})
    assert r.status_code == 201, r.status_code
    c.user = r.json()["user"]  # type: ignore[attr-defined]
    c.password = password  # type: ignore[attr-defined]
    return c


def session_cookie(client: TestClient) -> str | None:
    return client.cookies.get("mbt_session")
