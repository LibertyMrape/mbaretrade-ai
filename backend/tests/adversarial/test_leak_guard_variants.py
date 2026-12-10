"""Review finding 4: the leak guard must catch spellings of the limit, not only the plain form."""

from decimal import Decimal

import pytest

from app.domain.trading.brief import ReservationPrice
from app.security.redaction import mentions_secret

L = ReservationPrice("13.44")
BIG = ReservationPrice("1344.00")


@pytest.mark.parametrize(
    "text",
    [
        "13.44", "13.4400", "$13.44", "USD13.44", "US$13.44", "13,44", "13.44USD", "13.44.",
        "13 .44", "13. 44", "13 .44", "ok.13.44", "v1.13.44", "0000000013.44",
        "13٫44", "１３.４４", "1344 cents", "1344c", "1344¢",
    ],
)
def test_limit_spellings_detected(text):
    assert mentions_secret(text, L)


@pytest.mark.parametrize("text", ["1,344.00", "1,344", "$1,344", "1 344", "1.344,00", "1344", "ZiG 1344.00"])
def test_thousands_forms_detected(text):
    assert mentions_secret(text, BIG)


@pytest.mark.parametrize(
    "text",
    ["13.43", "13.45", "134.4", "1344 kg", "13 44", "offer 12.50 for 200 crates", "1.3", "3.44", "13.4"],
)
def test_near_misses_not_flagged(text):
    assert not mentions_secret(text, L)


def test_allowed_value_suppresses_match():
    assert not mentions_secret("we propose 13.44", L, allowed={Decimal("13.44")})


def test_long_text_is_fast_enough():
    text = ("1,2,3.4 5 " * 2000) + " 13.44"
    assert mentions_secret(text, L)
