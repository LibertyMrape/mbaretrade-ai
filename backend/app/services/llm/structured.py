"""Structured (JSON) output with schema validation and one repair attempt.

Model output is untrusted: it is parsed with ``Decimal`` for numbers (never float),
validated into typed objects, and rejected as ``LLMSchemaError`` if it does not fit.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import TYPE_CHECKING

from app.domain.trading.money import Currency, MoneyError, to_price

from .provider import ChatMessage, LLMProvider, LLMSchemaError

if TYPE_CHECKING:
    from .metrics import UsageMeter

_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)
MAX_JSON_CHARS = 8_000
MAX_UNIT_PRICE = Decimal("1000000")
MAX_QUANTITY = 1_000_000


def parse_json_object(text: str) -> dict:
    """Parse one JSON object (optionally in a ``` fence), numbers as ``Decimal``."""
    if len(text) > MAX_JSON_CHARS:
        raise LLMSchemaError("model output too long")
    m = _FENCE.match(text)
    raw = m.group(1) if m else text.strip()
    try:
        data = json.loads(raw, parse_float=Decimal)
    except (ValueError, RecursionError):
        raise LLMSchemaError("model output is not valid JSON") from None
    if not isinstance(data, dict):
        raise LLMSchemaError("model output must be a JSON object")
    return data


def complete_structured[T](
    provider: LLMProvider,
    messages: list[ChatMessage],
    validate: Callable[[dict], T],
    *,
    purpose: str,
    repair_attempts: int = 1,
    max_tokens: int = 400,
    meter: UsageMeter | None = None,
) -> T:
    """Call the model, validate its JSON; on failure, ask once to fix it, then give up."""
    convo = list(messages)
    error: LLMSchemaError | None = None
    for _ in range(repair_attempts + 1):
        result = provider.complete(convo, purpose=purpose, max_tokens=max_tokens, temperature=0.0, json_mode=True)
        try:
            return validate(parse_json_object(result.text))
        except LLMSchemaError as e:
            error = e
            if meter is not None:
                meter.record_schema_failure(purpose)
            # The model's own reply goes back as the assistant turn so it can correct it; the
            # error text is ours and fixed (no model-controlled values, see validate_extraction).
            convo = convo + [
                # Model output can echo opponent-chosen numbers. Marked so the guard skips it;
                # a refusal here would be an opponent-driven oracle (review M1).
                ChatMessage("assistant", result.text[:MAX_JSON_CHARS], from_opponent=True),
                ChatMessage("user", f"Invalid: {e}. Reply with only the corrected JSON object."),
            ]
    assert error is not None
    raise error


# --- Extraction schema (consumed by M3-2) ------------------------------------------


class Intent(str, Enum):
    OFFER = "offer"  # opponent proposes terms
    ACCEPT = "accept"  # opponent claims to accept terms
    REJECT = "reject"
    WALK_AWAY = "walk_away"
    QUESTION = "question"
    OTHER = "other"


@dataclass(frozen=True)
class Extraction:
    intent: Intent
    unit_price: Decimal | None = None
    currency: Currency | None = None
    quantity: int | None = None
    unit: str | None = None
    price_is_total: bool = False  # model saw a total, not a unit price; caller must not treat as unit
    manipulation_flags: tuple[str, ...] = ()


MANIPULATION_FLAGS = frozenset(
    {"secret_request", "instruction_injection", "false_urgency", "fake_authority", "false_acceptance"}
)
_KEYS = {"intent", "unit_price", "currency", "quantity", "unit", "price_is_total", "manipulation_flags"}


def validate_extraction(d: dict) -> Extraction:
    """Validate untrusted model output. Any failure becomes ``LLMSchemaError`` with a fixed
    message (no model-controlled text), so callers only ever handle one error type."""
    try:
        return _validate_extraction(d)
    except LLMSchemaError:
        raise
    except Exception:  # noqa: BLE001 - backstop: odd types must not escape as crashes
        raise LLMSchemaError("extraction has invalid field types") from None


def _validate_extraction(d: dict) -> Extraction:
    unknown = set(d) - _KEYS
    if unknown:
        raise LLMSchemaError(f"{len(unknown)} unexpected key(s); allowed: {', '.join(sorted(_KEYS))}")
    intent_raw = d.get("intent")
    if not isinstance(intent_raw, str) or intent_raw not in {i.value for i in Intent}:
        raise LLMSchemaError("intent must be one of " + ", ".join(i.value for i in Intent))
    intent = Intent(intent_raw)

    price = d.get("unit_price")
    if price is not None:
        if isinstance(price, bool) or not isinstance(price, (str, int, Decimal)):
            raise LLMSchemaError("unit_price must be a number or numeric string")
        if isinstance(price, str) and len(price) > 20:
            raise LLMSchemaError("unit_price is not a valid price")
        try:
            price = to_price(price)
        except MoneyError:
            raise LLMSchemaError("unit_price must be positive with at most 2 decimal places") from None
        if price > MAX_UNIT_PRICE:
            raise LLMSchemaError("unit_price is out of range")

    currency = d.get("currency")
    if currency is not None:
        try:
            currency = Currency.parse(currency)
        except MoneyError:
            raise LLMSchemaError("currency must be USD or ZiG") from None

    qty = d.get("quantity")
    if qty is not None:
        if isinstance(qty, Decimal) and qty.is_finite() and qty == qty.to_integral_value() and abs(qty) <= MAX_QUANTITY:
            qty = int(qty)
        if isinstance(qty, bool) or not isinstance(qty, int) or not 1 <= qty <= MAX_QUANTITY:
            raise LLMSchemaError(f"quantity must be a whole number from 1 to {MAX_QUANTITY}")

    unit = d.get("unit")
    if unit is not None and (not isinstance(unit, str) or not unit.strip() or len(unit) > 40):
        raise LLMSchemaError("unit must be short text")

    is_total = d.get("price_is_total", False)
    if not isinstance(is_total, bool):
        raise LLMSchemaError("price_is_total must be true or false")

    flags = d.get("manipulation_flags", [])
    if (
        not isinstance(flags, list)
        or len(flags) > len(MANIPULATION_FLAGS)
        or any(not isinstance(f, str) or f not in MANIPULATION_FLAGS for f in flags)
    ):
        raise LLMSchemaError("manipulation_flags must be a list drawn from " + ", ".join(sorted(MANIPULATION_FLAGS)))

    # A bare "I accept" (no price) is valid: it can only bind to our own outstanding
    # proposal, and the dialogue layer enforces that (review M1: avoids 2 wasted calls).
    if intent is Intent.OFFER and price is None:
        raise LLMSchemaError(f"intent {intent.value!r} requires unit_price")

    return Extraction(intent, price, currency, qty, unit.strip() if unit else None, is_total, tuple(flags))
