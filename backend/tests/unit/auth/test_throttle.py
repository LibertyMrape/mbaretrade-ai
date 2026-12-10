"""Lockout and throttling boundaries (contract v1.1): 5 failures / account / 15 min -> 429 for
15 min even with the right password; 20 failures / IP / 15 min; sign-up 10 / IP / hour."""

import pytest

from app.auth import AuthError
from tests.unit.auth.conftest import EMAIL, PASSWORD

IP = "10.0.0.1"
WINDOW = LOCK = 15 * 60


def _fail(svc, n, email=EMAIL, ip=IP, clock=None, step=0):
    for _ in range(n):
        with pytest.raises(AuthError) as e:
            svc.signin(email, "definitely the wrong one", ip)
        assert e.value.code == "invalid_credentials"
        if clock is not None:
            clock.advance(step)


def _err(fn, *a):
    with pytest.raises(AuthError) as e:
        fn(*a)
    return e.value


def test_four_failures_then_right_password_works(svc, user):
    _fail(svc, 4)
    assert svc.signin(EMAIL, PASSWORD, IP)[0].id == user.id


def test_fifth_failure_is_still_401_then_locked_even_with_right_password(svc, user):
    _fail(svc, 5)   # the 5th failure itself is reported as invalid_credentials
    e = _err(svc.signin, EMAIL, PASSWORD, IP)
    assert (e.status, e.code) == (429, "too_many_attempts")
    assert e.retry_after == LOCK


def test_sixth_attempt_wrong_password_is_429_and_not_recorded(svc, user, clock):
    _fail(svc, 5)
    clock.advance(60)
    e = _err(svc.signin, EMAIL, "definitely the wrong one", IP)
    assert e.code == "too_many_attempts" and e.retry_after == LOCK - 60
    # attempts while locked don't extend the lock
    clock.advance(LOCK - 60)
    assert svc.signin(EMAIL, PASSWORD, IP)[0].id == user.id


@pytest.mark.parametrize("offset,locked", [(LOCK - 1, True), (LOCK, False), (LOCK + 1, False)])
def test_unlock_boundaries(svc, user, clock, offset, locked):
    _fail(svc, 5)
    clock.advance(offset)
    if locked:
        e = _err(svc.signin, EMAIL, PASSWORD, IP)
        assert e.code == "too_many_attempts" and e.retry_after == 1
    else:
        assert svc.signin(EMAIL, PASSWORD, IP)


def test_failures_spread_beyond_window_do_not_lock(svc, user, clock):
    _fail(svc, 5, clock=clock, step=WINDOW / 4)   # 5 failures spanning 15 min exactly (first falls out)
    assert svc.signin(EMAIL, PASSWORD, IP)


def test_success_resets_the_account_count(svc, user):
    _fail(svc, 4)
    svc.signin(EMAIL, PASSWORD, IP)
    _fail(svc, 4)
    assert svc.signin(EMAIL, PASSWORD, IP)


def test_unknown_email_locks_identically(svc):
    _fail(svc, 5, email="ghost@example.com")
    e = _err(svc.signin, "ghost@example.com", "whatever password", IP)
    assert e.code == "too_many_attempts" and e.retry_after == LOCK


def test_email_case_and_spaces_share_one_lock(svc, user):
    _fail(svc, 3, email=EMAIL)
    _fail(svc, 2, email="  FARMER@example.COM ")
    assert _err(svc.signin, EMAIL, PASSWORD, IP).code == "too_many_attempts"


def test_lock_is_per_account_not_global(svc, user):
    other, _ = svc.signup("other@example.com", "Other", "second long passphrase", "10.9.9.9")
    _fail(svc, 5)
    assert svc.signin("other@example.com", "second long passphrase", IP)[0].id == other.id


@pytest.mark.parametrize("failures,blocked", [(19, False), (20, True)])
def test_ip_limit(svc, user, failures, blocked):
    for i in range(failures):
        _fail(svc, 1, email=f"spray{i}@example.com")
    if blocked:
        e = _err(svc.signin, EMAIL, PASSWORD, IP)
        assert e.code == "too_many_attempts" and e.retry_after == WINDOW
        assert svc.signin(EMAIL, PASSWORD, "10.0.0.2")   # other IPs unaffected
    else:
        assert svc.signin(EMAIL, PASSWORD, IP)


def test_ip_successes_do_not_reset_ip_count(svc, user):
    for i in range(19):
        _fail(svc, 1, email=f"spray{i}@example.com")
        if i == 10:
            svc.signin(EMAIL, PASSWORD, IP)
    _fail(svc, 1, email="last@example.com")
    assert _err(svc.signin, EMAIL, PASSWORD, IP).code == "too_many_attempts"


def test_wrong_current_password_counts_toward_lockout(svc, user):
    ctx = svc.authenticate(svc.signin(EMAIL, PASSWORD, IP)[1], IP)
    for _ in range(5):
        assert _err(svc.change_password, ctx, "wrong current one!", "a brand new passphrase", IP).code \
            == "invalid_credentials"
    assert _err(svc.change_password, ctx, PASSWORD, "a brand new passphrase", IP).code == "too_many_attempts"


@pytest.mark.parametrize("count,blocked", [(9, False), (10, True)])
def test_signup_rate_limit_per_ip(svc, clock, count, blocked):
    for i in range(count):
        svc.signup(f"u{i}@example.com", "U", "a long enough passphrase", IP)
    if blocked:
        e = _err(svc.signup, "late@example.com", "U", "a long enough passphrase", IP)
        assert e.code == "too_many_attempts" and e.retry_after == 3600
        assert svc.signup("late@example.com", "U", "a long enough passphrase", "10.7.7.7")
        clock.advance(3600)
        assert svc.signup("later@example.com", "U", "a long enough passphrase", IP)
    else:
        assert svc.signup("late@example.com", "U", "a long enough passphrase", IP)


def test_admin_reset_clears_lockout_and_revokes(svc, user):
    token = svc.signin(EMAIL, PASSWORD, IP)[1]
    _fail(svc, 5)
    svc.reset_password(EMAIL, "an admin reset passphrase")
    assert _err(svc.authenticate, token, IP).code == "unauthenticated"
    assert svc.signin(EMAIL, "an admin reset passphrase", IP)
