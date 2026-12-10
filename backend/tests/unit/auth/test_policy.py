"""NIST SP 800-63B password policy, email and display-name rules (contract v1.1)."""

import pytest

from app.auth.policy import (
    PolicyError,
    check_password,
    common_passwords,
    normalise_email,
    validate_display_name,
)

EMAIL = "farmer@example.com"


@pytest.mark.parametrize("length,ok", [(11, False), (12, True), (128, True), (129, False)])
def test_length_boundaries(length, ok):
    pw = ("tq7#Zx9!" * 20)[:length]
    if ok:
        assert check_password(pw, EMAIL) == pw
    else:
        with pytest.raises(PolicyError) as e:
            check_password(pw, EMAIL)
        assert e.value.field == "password"


def test_length_is_counted_after_nfkc():
    # 12 code points after NFKC: "\ufb01" (fi ligature) expands to 2 characters.
    assert check_password("\ufb01" + "x7#kq2mz!p", EMAIL)            # 11 raw, 12 normalised
    with pytest.raises(PolicyError):
        check_password("\u00c5" * 11, EMAIL)                         # 11 either way


def test_list_has_at_least_1000_entries():
    assert len(common_passwords()) >= 1000


@pytest.mark.parametrize("pw", ["password1234", "Password1234", "PASSWORD1234", "qwertyuiop123", "111111111111",
                                "iloveyou1234", "1q2w3e4r5t6y"])
def test_common_passwords_rejected_case_insensitively(pw):
    with pytest.raises(PolicyError) as e:
        check_password(pw, EMAIL)
    assert "common" in e.value.reason


@pytest.mark.parametrize("pw", ["farmer@example.com", "FARMER@EXAMPLE.COM", "my-farmer-pass-99", "xxFarmerxxxxxx"])
def test_contains_email_or_local_part(pw):
    with pytest.raises(PolicyError) as e:
        check_password(pw, EMAIL)
    assert "email" in e.value.reason


def test_no_composition_rules_and_unicode_allowed():
    assert check_password("all lowercase words here", EMAIL)
    assert check_password("\u0645\u0631\u062d\u0628\u0627 \u0628\u0643\u0645 \u064a\u0627 \u0623\u0635\u062f\u0642\u0627\u0621", EMAIL)
    assert check_password("\U0001f33d\U0001f954\U0001f345 market day \U0001f69a", EMAIL)


def test_reason_never_echoes_input():
    secret = "SECRETSECRET-password"
    for candidate in [secret[:5], secret * 10, "password1234"]:
        with pytest.raises(PolicyError) as e:
            check_password(candidate, EMAIL)
        assert candidate not in e.value.reason


@pytest.mark.parametrize("raw,expected", [("  Farmer@Example.COM ", "farmer@example.com"),
                                          ("a.b+tag@sub.example.co.zw", "a.b+tag@sub.example.co.zw")])
def test_email_normalised(raw, expected):
    assert normalise_email(raw) == expected


@pytest.mark.parametrize("raw", ["", "plain", "a@b", "a@@b.co", "a b@c.co", "a@b.c", "x@y.co\nb.co", "a..b@c.co",
                                 "<script>@x.co", "a@b.co'; DROP TABLE users;--", "\u0430@b.co",
                                 "a" * 65 + "@b.co", "a@" + "b" * 250 + ".co"])
def test_bad_emails_rejected(raw):
    with pytest.raises(PolicyError) as e:
        normalise_email(raw)
    assert e.value.field == "email"


def test_email_254_boundary():
    domain = "d" * 63 + "." + "d" * 63 + "." + "d" * 58 + ".co"
    email = "a" * 64 + "@" + domain
    assert len(email) == 254 and normalise_email(email) == email
    with pytest.raises(PolicyError):
        normalise_email("a" * 64 + "@d" + domain)  # 255


@pytest.mark.parametrize("name,ok", [("A", True), ("x" * 60, True), ("x" * 61, False), ("", False), ("   ", False),
                                     ("Tendai\x00", False), ("Tendai\n", True), ("Ten\ndai", False),
                                     ("Ten\u202edai", False), ("Ten\u200bdai", False), ("Tendai Moyo", True),
                                     ("Ch\u00ebng \U0001f33d", True), ("<b>bold</b>", True)])
def test_display_name(name, ok):
    if ok:
        assert validate_display_name(name) == name.strip()
    else:
        with pytest.raises(PolicyError):
            validate_display_name(name)
