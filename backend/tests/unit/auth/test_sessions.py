"""Session lifecycle: issue, validate, slide, idle/absolute timeouts (boundaries with a fake clock),
revoke, revoke-all, rotation on sign-in and password change."""

import logging

import pytest

from app.auth import AuthError
from app.auth.store import ACTIVE, EXPIRED, REVOKED
from tests.unit.auth.conftest import EMAIL, PASSWORD

IP = "10.0.0.1"
IDLE, ABSOLUTE = 15 * 60, 8 * 60 * 60


def _code(fn, *a):
    with pytest.raises(AuthError) as e:
        fn(*a)
    return e.value.code


def test_defaults_match_contract(settings):
    assert (settings.idle_timeout_s, settings.absolute_timeout_s) == (IDLE, ABSOLUTE)


def test_token_is_opaque_256_bit_and_only_its_hash_is_stored(svc, user):
    token = svc.issue(user.id)
    assert len(token) >= 43  # 32 bytes, urlsafe base64
    with svc.store._conn() as c:
        rows = [r[0] for r in c.execute("SELECT token_sha256 FROM auth_sessions")]
    assert token not in rows and all(len(r) == 64 for r in rows)


def test_unknown_missing_and_garbage_tokens(svc):
    for t in [None, "", "nope", "x" * 129, "é" * 43]:
        assert _code(svc.authenticate, t, IP) == "unauthenticated"


@pytest.mark.parametrize("offset,ok", [(IDLE - 1, True), (IDLE, False), (IDLE + 1, False)])
def test_idle_timeout_boundaries(svc, user, clock, offset, ok):
    token = svc.issue(user.id)
    clock.advance(offset)
    if ok:
        assert svc.authenticate(token, IP).user.id == user.id
    else:
        assert _code(svc.authenticate, token, IP) == "session_expired"
        assert _code(svc.authenticate, token, IP) == "session_expired"  # stays expired, not "unknown"


def test_activity_slides_idle_but_not_absolute(svc, user, clock):
    token = svc.issue(user.id)
    for _ in range(ABSOLUTE // (IDLE - 60)):
        clock.advance(IDLE - 60)
        ctx = svc.authenticate(token, IP)
        assert svc.idle_expires_at(ctx) == clock() + IDLE
    # never idle, but the absolute lifetime still ends the session


@pytest.mark.parametrize("offset,ok", [(ABSOLUTE - 1, True), (ABSOLUTE, False), (ABSOLUTE + 1, False)])
def test_absolute_timeout_boundaries(svc, user, clock, offset, ok):
    token = svc.issue(user.id)
    start = clock()
    while clock() + (IDLE - 1) < start + offset:  # keep it active so only the absolute limit applies
        clock.advance(IDLE - 1)
        svc.authenticate(token, IP)
    clock.t = start + offset
    if ok:
        ctx = svc.authenticate(token, IP)
        assert svc.expires_at(ctx) == start + ABSOLUTE
    else:
        assert _code(svc.authenticate, token, IP) == "session_expired"


def test_custom_timeouts_from_env():
    from app.auth.config import AuthSettings
    s = AuthSettings.from_env({"AUTH_IDLE_TIMEOUT_S": "60", "AUTH_ABSOLUTE_TIMEOUT_S": "3600",
                               "AUTH_COOKIE_SECURE": "0", "AUTH_ALLOW_SIGNUP": "0", "AUTH_DB_PATH": "x/y.db"})
    assert (s.idle_timeout_s, s.absolute_timeout_s, s.cookie_secure, s.allow_signup) == (60, 3600, False, False)
    assert str(s.db_path).replace("\\", "/") == "x/y.db"
    d = AuthSettings.from_env({})
    assert d.cookie_secure is True and d.allow_signup is True and d.db_path.name == "mbaretrade.db"
    for bad in ["0", "-5", "abc"]:
        with pytest.raises(ValueError):
            AuthSettings.from_env({"AUTH_IDLE_TIMEOUT_S": bad})


def test_expiry_is_audited_once(svc, user, clock, caplog):
    token = svc.issue(user.id)
    clock.advance(IDLE)
    with caplog.at_level(logging.INFO, logger="mbaretrade.audit"):
        for _ in range(3):
            _code(svc.authenticate, token, IP)
    assert sum('"session_expired"' in r.message for r in caplog.records) == 1


def test_signin_rotates_and_revokes_presented_token(svc, user):
    _, first = svc.signin(EMAIL, PASSWORD, IP)
    _, second = svc.signin(EMAIL, PASSWORD, IP, old_token=first)
    assert first != second
    assert _code(svc.authenticate, first, IP) == "unauthenticated"
    assert svc.authenticate(second, IP).user.id == user.id


def test_signout_revokes(svc, user):
    _, token = svc.signin(EMAIL, PASSWORD, IP)
    svc.signout(token, IP)
    assert _code(svc.authenticate, token, IP) == "unauthenticated"
    svc.signout(token, IP)    # idempotent
    svc.signout(None, IP)     # already signed out


def test_signout_all_revokes_every_session_of_that_user_only(svc, user):
    tokens = [svc.signin(EMAIL, PASSWORD, IP)[1] for _ in range(3)]
    other, other_token = svc.signup("other@example.com", "Other", "second long passphrase", IP)
    svc.signout_all(svc.authenticate(tokens[0], IP), IP)
    for t in tokens:
        assert _code(svc.authenticate, t, IP) == "unauthenticated"
    assert svc.authenticate(other_token, IP).user.id == other.id


def test_password_change_rotates_and_revokes_all_others(svc, user):
    a = svc.signin(EMAIL, PASSWORD, IP)[1]
    b = svc.signin(EMAIL, PASSWORD, IP)[1]
    new_token = svc.change_password(svc.authenticate(a, IP), PASSWORD, "a brand new passphrase", IP)
    assert new_token not in (a, b)
    assert _code(svc.authenticate, a, IP) == "unauthenticated"
    assert _code(svc.authenticate, b, IP) == "unauthenticated"
    assert svc.authenticate(new_token, IP).user.id == user.id
    assert _code(svc.signin, EMAIL, PASSWORD, IP) == "invalid_credentials"
    assert svc.signin(EMAIL, "a brand new passphrase", IP)


def test_password_change_wrong_current_and_weak_new(svc, user):
    ctx = svc.authenticate(svc.signin(EMAIL, PASSWORD, IP)[1], IP)
    assert _code(svc.change_password, ctx, "wrong current password", "a brand new passphrase", IP) \
        == "invalid_credentials"
    assert _code(svc.change_password, ctx, PASSWORD, "short", IP) == "weak_password"
    assert _code(svc.change_password, ctx, PASSWORD, "password1234", IP) == "weak_password"


def test_session_states(svc, user, clock):
    t1, t2 = svc.issue(user.id), svc.issue(user.id)
    svc.revoke(t1)
    clock.advance(IDLE)
    _code(svc.authenticate, t2, IP)
    with svc.store._conn() as c:
        states = sorted(r[0] for r in c.execute("SELECT revoked FROM auth_sessions"))
    assert set(states) <= {ACTIVE, REVOKED, EXPIRED} and REVOKED in states and EXPIRED in states


def test_deleted_user_sessions_are_unauthenticated(svc, user):
    token = svc.issue(user.id)
    with svc.store._conn() as c:
        c.execute("DELETE FROM users WHERE id = ?", (user.id,))
    assert _code(svc.authenticate, token, IP) == "unauthenticated"
