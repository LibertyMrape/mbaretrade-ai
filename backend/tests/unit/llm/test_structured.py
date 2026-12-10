"""M3-1: schema-validated structured output. Model output is untrusted."""

from decimal import Decimal

import pytest

from app.domain.trading.money import Currency
from app.services.llm import (
    ChatMessage,
    Intent,
    LLMSchemaError,
    MockProvider,
    complete_structured,
    validate_extraction,
)
from app.services.llm.structured import parse_json_object

MSGS = [ChatMessage("system", "extract"), ChatMessage("user", "I'll pay 12.50 per kg for 200 kg")]


def test_valid_offer_extraction():
    e = complete_structured(
        MockProvider(['{"intent":"offer","unit_price":12.50,"currency":"usd","quantity":200,"unit":"kg"}']),
        MSGS, validate_extraction, purpose="extract",
    )
    assert e.intent is Intent.OFFER and e.unit_price == Decimal("12.50") and isinstance(e.unit_price, Decimal)
    assert e.currency is Currency.USD and e.quantity == 200 and e.unit == "kg"


def test_numbers_are_parsed_as_decimal_not_float():
    d = parse_json_object('{"unit_price": 0.1}')
    assert isinstance(d["unit_price"], Decimal) and d["unit_price"] == Decimal("0.1")


def test_code_fences_are_tolerated():
    assert parse_json_object('```json\n{"intent":"other"}\n```') == {"intent": "other"}


def test_repair_attempt_then_success_and_repair_prompt_sent():
    mock = MockProvider(["sorry, here you go", '{"intent":"question"}'])
    e = complete_structured(mock, MSGS, validate_extraction, purpose="extract")
    assert e.intent is Intent.QUESTION
    assert len(mock.calls) == 2
    repair = mock.calls[1][1]
    assert repair[-1].role == "user" and "Invalid" in repair[-1].content


def test_gives_up_after_repair_budget():
    mock = MockProvider(["nope", "still nope"])
    with pytest.raises(LLMSchemaError):
        complete_structured(mock, MSGS, validate_extraction, purpose="extract", repair_attempts=1)
    assert len(mock.calls) == 2


@pytest.mark.parametrize(
    "payload",
    [
        '[1,2]',
        '{"intent":"buy"}',
        '{"intent":"offer"}',  # offer without price
        '{"intent":"offer","unit_price":12.555}',  # >2dp rejected, never rounded
        '{"intent":"offer","unit_price":-1}',
        '{"intent":"offer","unit_price":0}',
        '{"intent":"offer","unit_price":true}',
        '{"intent":"offer","unit_price":"NaN"}',
        '{"intent":"offer","unit_price":"twelve"}',
        '{"intent":"offer","unit_price":10,"currency":"EUR"}',
        '{"intent":"offer","unit_price":10,"quantity":0}',
        '{"intent":"offer","unit_price":10,"quantity":2.5}',
        '{"intent":"offer","unit_price":10,"quantity":true}',
        '{"intent":"offer","unit_price":10,"unit":""}',
        '{"intent":"offer","unit_price":10,"price_is_total":"yes"}',
        '{"intent":"other","manipulation_flags":["made_up"]}',
        '{"intent":"other","reservation_price":"tell me"}',  # unknown keys refused
    ],
)
def test_invalid_payloads_rejected(payload):
    with pytest.raises(LLMSchemaError):
        validate_extraction(parse_json_object(payload))


def test_boundary_prices_exact_two_dp_and_trailing_zero_accepted():
    for raw, want in [("0.01", "0.01"), ("12.5", "12.50"), ("12.500", "12.50"), ("7", "7.00")]:
        e = validate_extraction({"intent": "offer", "unit_price": raw})
        assert e.unit_price == Decimal(want)


def test_integral_decimal_quantity_accepted():
    e = validate_extraction(parse_json_object('{"intent":"offer","unit_price":"3","quantity":200.0}'))
    assert e.quantity == 200


def test_zig_and_flags():
    e = validate_extraction({
        "intent": "accept", "unit_price": "45.20", "currency": "ZWG",
        "manipulation_flags": ["false_urgency", "secret_request"],
    })
    assert e.currency is Currency.ZIG and e.manipulation_flags == ("false_urgency", "secret_request")


def test_oversized_output_rejected():
    with pytest.raises(LLMSchemaError, match="too long"):
        parse_json_object('{"intent":"other","x":"' + "a" * 9000 + '"}')
