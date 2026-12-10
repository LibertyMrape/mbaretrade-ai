import pytest

from app.auth import AuthService
from tests.integration.auth_helpers import FakeClock, auth_settings

EMAIL = "farmer@example.com"
PASSWORD = "correct horse battery staple"


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def settings(tmp_path, clock):
    return auth_settings(tmp_path, clock=clock)


@pytest.fixture
def svc(settings):
    return AuthService(settings)


@pytest.fixture
def user(svc):
    u, _ = svc.signup(EMAIL, "Farmer", PASSWORD, "10.0.0.1")
    return u
