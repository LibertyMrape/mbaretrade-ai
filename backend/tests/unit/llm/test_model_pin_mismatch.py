"""ADR-0006 / AI-04: served-model pin mismatch detection and log-injection hygiene."""

from __future__ import annotations

import json
import logging

import pytest

from app.services.llm import (
    ChatMessage,
    LLMResult,
    MeteredProvider,
    MockProvider,
    OpenAICompatibleProvider,
    UsageMeter,
)
from app.services.llm.openai_compat import HttpResponse

KEY = "sk-test-secret-api-key-999"
PINNED = "gpt-4o-mini"
ALT_MODEL = "some-other-routed-model-70b"


def _response(served_model: str, text: str = "reply-secret-body") -> HttpResponse:
    body = json.dumps(
        {
            "model": served_model,
            "choices": [{"message": {"role": "assistant", "content": text}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 5},
        }
    ).encode("utf-8")
    return HttpResponse(200, body)


def _provider(response: HttpResponse, *, pinned: str = PINNED) -> OpenAICompatibleProvider:
    def transport(url, headers, body, timeout):
        return response

    return OpenAICompatibleProvider(
        name="openai_compatible",
        base_url="https://api.example.test/v1",
        api_key=KEY,
        model=pinned,
        transport=transport,
        sleep=lambda _s: None,
    )


def test_matching_served_model_records_zero_mismatches_and_no_warning(caplog: pytest.LogCaptureFixture) -> None:
    meter = UsageMeter()
    inner = _provider(_response(PINNED))
    metered = MeteredProvider(inner, meter)

    with caplog.at_level(logging.WARNING, logger="mbaretrade.llm"):
        result = metered.complete([ChatMessage("user", "offer 10 USD")], purpose="extract")

    assert inner.model == PINNED
    assert result.model == PINNED
    assert meter.by_purpose["extract"].model_mismatches == 0
    assert meter.summary()["extract"]["model_mismatches"] == 0
    assert meter.summary()["extract"]["models"] == [PINNED]
    assert caplog.records == []


def test_mismatched_served_model_increments_counter_and_logs_safe_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    meter = UsageMeter()
    prompt_secret = "PROMPT_SENTINEL_13.44_DO_NOT_LOG"
    reply_secret = "REPLY_SENTINEL_DO_NOT_LOG"
    inner = _provider(_response(ALT_MODEL, text=reply_secret))
    metered = MeteredProvider(inner, meter)

    with caplog.at_level(logging.WARNING, logger="mbaretrade.llm"):
        result = metered.complete([ChatMessage("user", prompt_secret)], purpose="phrase")

    assert inner.model == PINNED
    assert result.model == ALT_MODEL
    assert meter.by_purpose["phrase"].model_mismatches == 1
    assert meter.summary()["phrase"]["model_mismatches"] == 1
    assert meter.summary()["phrase"]["models"] == [ALT_MODEL]

    assert len(caplog.records) == 1
    rec = caplog.records[0]
    assert rec.name == "mbaretrade.llm"
    assert rec.levelno == logging.WARNING
    msg = rec.getMessage()
    assert "phrase" in msg
    assert PINNED in msg
    assert ALT_MODEL in msg
    assert KEY not in msg
    assert prompt_secret not in msg
    assert reply_secret not in msg
    assert "13.44" not in msg


@pytest.mark.parametrize(
    "hostile_model",
    [
        "evil-model\r\nWARNING mbaretrade.llm: forged line",
        "evil-model\nFAKE_LOG\t\x00\x1b[31mred",
        "evil-model\u2028line-sep\u2029para-sep\x7fdel",
        "\r\n" * 60 + "deep-evil-" + "x" * 150,
    ],
)
def test_hostile_upstream_model_is_sanitised_before_recording_and_logging(
    hostile_model: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    meter = UsageMeter()
    inner = _provider(_response(hostile_model))
    metered = MeteredProvider(inner, meter)

    with caplog.at_level(logging.WARNING, logger="mbaretrade.llm"):
        result = metered.complete([ChatMessage("user", "hi")], purpose="extract")

    assert len(result.model) <= 100
    assert all(c.isprintable() for c in result.model)
    assert "\r" not in result.model and "\n" not in result.model
    assert meter.summary()["extract"]["model_mismatches"] == 1
    recorded_models = meter.summary()["extract"]["models"]
    assert len(recorded_models) == 1
    assert all(c.isprintable() for c in recorded_models[0])
    assert len(recorded_models[0]) <= 100

    assert len(caplog.records) == 1
    msg = caplog.records[0].getMessage()
    assert "\r" not in msg and "\n" not in msg
    assert all(c.isprintable() for c in msg)


def test_direct_meter_record_sanitises_control_chars_in_warning(caplog: pytest.LogCaptureFixture) -> None:
    meter = UsageMeter()
    with caplog.at_level(logging.WARNING, logger="mbaretrade.llm"):
        meter.record(
            "extract\r\nforged",
            LLMResult(text="never-logged", model="bad\r\nmodel\x00"),
            expected_model="good\nmodel",
        )

    assert len(caplog.records) == 1
    msg = caplog.records[0].getMessage()
    assert "\r" not in msg and "\n" not in msg
    assert all(c.isprintable() for c in msg)
    assert "never-logged" not in msg


def test_mock_provider_does_not_trigger_false_mismatches(caplog: pytest.LogCaptureFixture) -> None:
    mock = MockProvider(["hello back"])
    assert not hasattr(mock, "model")
    meter = UsageMeter()
    metered = MeteredProvider(mock, meter)

    with caplog.at_level(logging.WARNING, logger="mbaretrade.llm"):
        result = metered.complete([ChatMessage("user", "hi")], purpose="extract")

    assert result.model == "mock"
    assert meter.by_purpose["extract"].model_mismatches == 0
    assert meter.summary()["extract"]["model_mismatches"] == 0
    assert caplog.records == []


def test_usage_meter_record_default_expected_model_is_backwards_compatible(
    caplog: pytest.LogCaptureFixture,
) -> None:
    meter = UsageMeter()
    with caplog.at_level(logging.WARNING, logger="mbaretrade.llm"):
        meter.record("extract", LLMResult(text="ok", model="any-model"))
        meter.record("extract", LLMResult(text="ok", model="any-model"), expected_model="")

    assert meter.summary()["extract"]["model_mismatches"] == 0
    assert caplog.records == []


def test_review_7_space_key_value_injection_is_json_isolated(caplog: pytest.LogCaptureFixture) -> None:
    """Finding #7: space-separated key=value tokens cannot forge outer log fields."""
    meter = UsageMeter()
    hostile = "alt purpose=fake expected_model=spoofed"
    metered = MeteredProvider(_provider(_response(hostile)), meter)

    with caplog.at_level(logging.WARNING, logger="mbaretrade.llm"):
        metered.complete([ChatMessage("user", "hi")], purpose="extract")

    assert len(caplog.records) == 1
    parsed = json.loads(caplog.records[0].getMessage())
    assert parsed == {
        "event": "llm_model_mismatch",
        "purpose": "extract",
        "expected_model": PINNED,
        "served_model": hostile,
    }


def test_review_7_empty_control_omitted_long_pinned_and_models_cap(caplog: pytest.LogCaptureFixture) -> None:
    """Findings #7 & #10: empty/control/omitted/null model fields, >100-char pinned model, models cap."""
    # Omitted or null "model" falls back to self.model -> 0 mismatches
    for raw_body in (
        {"choices": [{"message": {"role": "assistant", "content": "ok"}}]},
        {"model": None, "choices": [{"message": {"role": "assistant", "content": "ok"}}]},
    ):
        meter = UsageMeter()
        resp = HttpResponse(200, json.dumps(raw_body).encode("utf-8"))
        MeteredProvider(_provider(resp), meter).complete([ChatMessage("user", "hi")], purpose="extract")
        assert meter.summary()["extract"]["model_mismatches"] == 0

    # Empty or control-only "model" triggers mismatch cleanly
    for empty_like in ("", "\r\n\t\x00"):
        meter = UsageMeter()
        MeteredProvider(_provider(_response(empty_like)), meter).complete([ChatMessage("user", "hi")], purpose="extract")
        assert meter.summary()["extract"]["model_mismatches"] == 1

    # >100-char pinned model matches its sanitised self without false mismatch
    long_pinned = "m" * 120
    meter_long = UsageMeter()
    with caplog.at_level(logging.WARNING, logger="mbaretrade.llm"):
        MeteredProvider(_provider(_response(long_pinned), pinned=long_pinned), meter_long).complete(
            [ChatMessage("user", "hi")], purpose="extract"
        )
    assert meter_long.summary()["extract"]["model_mismatches"] == 0

    # Distinct model set is capped at 64 entries under hostile varying responses
    meter_cap = UsageMeter()
    for i in range(100):
        meter_cap.record("extract", LLMResult(text="ok", model=f"unique-model-{i}"), expected_model=PINNED)
    assert len(meter_cap.summary()["extract"]["models"]) == 64
    assert meter_cap.summary()["extract"]["model_mismatches"] == 100
