from decimal import Decimal

import pytest

from app.domain.trading.money import Currency, MoneyError, to_price
from app.domain.trading.offer import Offer


@pytest.mark.parametrize("raw,expected", [("12.5", "12.50"), ("8", "8.00"), (Decimal("13.44"), "13.44"), ("12.500", "12.50"), (7, "7.00")])
def test_to_price_valid(raw, expected):
    assert to_price(raw) == Decimal(expected)


@pytest.mark.parametrize("raw", [12.5, True, "abc", "NaN", "Infinity", "0", "-1", "13.445", "", None])
def test_to_price_rejects(raw):
    with pytest.raises(MoneyError):
        to_price(raw)


@pytest.mark.parametrize("raw,cur", [("usd", Currency.USD), (" ZiG ", Currency.ZIG), ("ZWG", Currency.ZIG), ("US$", Currency.USD)])
def test_currency_parse(raw, cur):
    assert Currency.parse(raw) is cur


@pytest.mark.parametrize("raw", ["ZWL", "rand", "", "$$"])
def test_currency_parse_rejects(raw):
    with pytest.raises(MoneyError):
        Currency.parse(raw)


def test_offer_total_is_unit_times_quantity():
    o = Offer(Decimal("12.35"), Currency.USD, 16, "15 kg pocket")
    assert o.total == Decimal("197.60")


@pytest.mark.parametrize("qty", [0, -3, 2.5, True, "4"])
def test_offer_rejects_bad_quantity(qty):
    with pytest.raises(MoneyError):
        Offer(Decimal("10"), Currency.USD, qty, "crate")


def test_same_terms_normalises_unit():
    a = Offer(Decimal("10"), Currency.USD, 3, "20-litre bucket")
    b = Offer(Decimal("10.00"), Currency.USD, 3, "20 litre  Bucket")
    assert a.same_terms(b)
    assert not a.same_terms(Offer(Decimal("10.01"), Currency.USD, 3, "20-litre bucket"))
