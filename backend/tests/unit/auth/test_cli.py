"""Admin CLI: create-user and reset-password, with getpass patched (never argv)."""

import pytest

from app.auth import AuthError, AuthService, cli
from tests.unit.auth.conftest import EMAIL, PASSWORD


def _answers(monkeypatch, *values):
    it = iter(values)
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": next(it))


def test_create_user_then_reset(monkeypatch, settings, capsys):
    _answers(monkeypatch, PASSWORD, PASSWORD)
    assert cli.main(["create-user", "--email", EMAIL, "--name", "Farmer"], settings=settings) == 0
    svc = AuthService(settings)
    _, token = svc.signin(EMAIL, PASSWORD, "1.1.1.1")
    _answers(monkeypatch, "a fresh admin passphrase", "a fresh admin passphrase")
    assert cli.main(["reset-password", "--email", EMAIL], settings=settings) == 0
    with pytest.raises(AuthError):
        svc.authenticate(token, "1.1.1.1")
    assert svc.signin(EMAIL, "a fresh admin passphrase", "1.1.1.1")
    out = capsys.readouterr()
    assert PASSWORD not in out.out + out.err and "a fresh admin passphrase" not in out.out + out.err


def test_mismatch_weak_and_unknown(monkeypatch, settings, capsys):
    _answers(monkeypatch, PASSWORD, PASSWORD + "x")
    assert cli.main(["create-user", "--email", EMAIL, "--name", "F"], settings=settings) == 2
    _answers(monkeypatch, "short", "short")
    assert cli.main(["create-user", "--email", EMAIL, "--name", "F"], settings=settings) == 1
    _answers(monkeypatch, PASSWORD, PASSWORD)
    assert cli.main(["reset-password", "--email", "nobody@example.com"], settings=settings) == 1
    _answers(monkeypatch, PASSWORD, PASSWORD)
    assert cli.main(["reset-password", "--email", "not an email"], settings=settings) == 1
    assert "short" not in capsys.readouterr().err
