import pytest

from tests.integration.auth_helpers import make_app, signed_in_client


@pytest.fixture
def auth_app(briefs, tmp_path):
    return make_app(briefs, tmp_path)


@pytest.fixture
def client(auth_app):
    """A signed-in client (session cookie + CSRF header)."""
    return signed_in_client(auth_app)
