"""M3-1: provider adapter, retry/timeout, guard, metrics, config. No network."""

import json
import pickle
from decimal import Decimal

import pytest

from app.domain.trading.brief import ReservationPrice
from app.services.llm import (
    ChatMessage,
    ConfigError,
    LLMError,
    LLMPromptRejected,
    LLMTimeoutError,
    LLMTransportError,
    MeteredProvider,
    MockProvider,
    OpenAICompatibleProvider,
    SecretGuardedProvider,
    UsageMeter,
    provider_from_env,
    read_env_file,
)
from app.services.llm.config import DEFAULT_MODEL
from app.services.llm.openai_compat import HttpResponse

KEY = "sk-test-not-a-real-key-123"
MSGS = [ChatMessage("user", "hello")]


def ok_body(text="hi", model="served-model", pt=7, ct=3):
    return json.dumps(
        {"model": model, "choices": [{"message": {"role": "assistant", "content": text}}],
         "usage": {"prompt_tokens": pt, "completion_tokens": ct}}
    ).encode()


class FakeTransport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, url, headers, body, timeout):
        self.requests.append((url, headers, json.loads(body), timeout))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def make(transport, **kw):
    sleeps = []
    p = OpenAICompatibleProvider(
        name="openai_compatible", base_url="https://api.example.test/v1", api_key=KEY, model="vendor/auto",
        transport=transport, sleep=sleeps.append, **kw,
    )
    return p, sleeps


# --- adapter ---------------------------------------------------------------------


def test_success_parses_text_model_usage_and_request_shape():
    t = FakeTransport(HttpResponse(200, ok_body()))
    p, _ = make(t, timeout_s=7)
    r = p.complete(MSGS, purpose="smoke", max_tokens=50, json_mode=True)
    assert (r.text, r.model, r.usage.prompt_tokens, r.usage.completion_tokens, r.attempts) == ("hi", "served-model", 7, 3, 1)
    url, headers, body, timeout = t.requests[0]
    assert url == "https://api.example.test/v1/chat/completions"
    assert headers["Authorization"] == f"Bearer {KEY}"
    assert body["model"] == "vendor/auto" and body["max_tokens"] == 50 and body["temperature"] == 0.0
    assert body["response_format"] == {"type": "json_object"}
    assert body["messages"] == [{"role": "user", "content": "hello"}]
    assert timeout == 7


@pytest.mark.parametrize("status", [429, 500, 503])
def test_retries_on_retryable_status_then_succeeds(status):
    t = FakeTransport(HttpResponse(status, b""), HttpResponse(200, ok_body()))
    p, sleeps = make(t, max_retries=2, backoff_s=0.5)
    assert p.complete(MSGS, purpose="x").attempts == 2
    assert sleeps == [0.5]


def test_retries_on_timeout_with_exponential_backoff_then_gives_up():
    t = FakeTransport(LLMTimeoutError("t"), LLMTimeoutError("t"), LLMTimeoutError("t"))
    p, sleeps = make(t, max_retries=2, backoff_s=0.5)
    with pytest.raises(LLMTimeoutError):
        p.complete(MSGS, purpose="x")
    assert len(t.requests) == 3 and sleeps == [0.5, 1.0]


def test_exhausted_5xx_raises_transport_error():
    t = FakeTransport(*[HttpResponse(502, b"")] * 3)
    p, _ = make(t, max_retries=2)
    with pytest.raises(LLMTransportError, match="HTTP 502"):
        p.complete(MSGS, purpose="x")


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_client_errors_are_not_retried(status):
    t = FakeTransport(HttpResponse(status, b'{"error":"bad"}'))
    p, sleeps = make(t)
    with pytest.raises(LLMTransportError, match=str(status)):
        p.complete(MSGS, purpose="x")
    assert len(t.requests) == 1 and sleeps == []


@pytest.mark.parametrize(
    "body", [b"not json", b"{}", b'{"choices": []}', b'{"choices": [{"message": {"content": null}}]}']
)
def test_malformed_envelope_raises(body):
    p, _ = make(FakeTransport(HttpResponse(200, body)))
    with pytest.raises(LLMTransportError, match="unreadable|no text"):
        p.complete(MSGS, purpose="x")


def test_missing_usage_defaults_to_zero_and_falls_back_to_configured_model():
    body = json.dumps({"choices": [{"message": {"content": "x"}}]}).encode()
    r = make(FakeTransport(HttpResponse(200, body)))[0].complete(MSGS, purpose="x")
    assert r.usage.total_tokens == 0 and r.model == "vendor/auto"


def test_key_never_in_repr_errors_or_pickle():
    t = FakeTransport(HttpResponse(401, KEY.encode()))  # even if the server echoes it back
    p, _ = make(t)
    assert KEY not in repr(p) and KEY not in str(p)
    with pytest.raises(LLMTransportError) as exc:
        p.complete(MSGS, purpose="x")
    assert KEY not in str(exc.value)
    with pytest.raises(TypeError):
        pickle.dumps(p)


@pytest.mark.parametrize("kw", [{"base_url": "http://insecure.test"}, {"api_key": ""}, {"model": ""}])
def test_constructor_rejects_bad_config(kw):
    args = dict(name="c", base_url="https://a.test", api_key=KEY, model="m") | kw
    with pytest.raises(ValueError):
        OpenAICompatibleProvider(**args)


def test_chat_message_rejects_bad_role():
    with pytest.raises(ValueError):
        ChatMessage("tool", "x")  # type: ignore[arg-type]


# --- secret guard ------------------------------------------------------------------

LIMIT = ReservationPrice("13.44")


@pytest.mark.parametrize("text", ["my max is 13.44", "13,44 is fine", "price 13.440?"])
def test_guard_blocks_prompt_containing_limit(text):
    inner = MockProvider(["never"])
    g = SecretGuardedProvider(inner, LIMIT)
    with pytest.raises(LLMPromptRejected) as exc:
        g.complete([ChatMessage("system", "rules"), ChatMessage("user", text)], purpose="extract")
    assert inner.calls == []  # nothing left the process
    assert "13.44" not in str(exc.value)


@pytest.mark.parametrize("text", ["offer 13.43", "offer 13.45", "offer 134.4", "1344 kg"])
def test_guard_allows_near_misses(text):
    g = SecretGuardedProvider(MockProvider(["ok"]), LIMIT)
    assert g.complete([ChatMessage("user", text)], purpose="x").text == "ok"


def test_guard_allows_explicitly_allowed_number():
    g = SecretGuardedProvider(MockProvider(["ok"]), LIMIT, allowed={Decimal("13.44")})
    assert g.complete([ChatMessage("user", "we propose 13.44")], purpose="x").text == "ok"


def test_guard_repr_does_not_reveal_limit():
    assert "13.44" not in repr(SecretGuardedProvider(MockProvider(), LIMIT))


# --- metrics -----------------------------------------------------------------------


def test_meter_records_tokens_latency_models_and_failures():
    meter = UsageMeter()
    m = MeteredProvider(MockProvider(["a b", LLMTimeoutError("t"), "c"]), meter)
    m.complete([ChatMessage("user", "one two three")], purpose="extract")
    with pytest.raises(LLMError):
        m.complete(MSGS, purpose="extract")
    m.complete(MSGS, purpose="phrase")
    s = meter.summary()
    assert s["extract"]["calls"] == 2 and s["extract"]["failures"] == 1
    assert s["extract"]["prompt_tokens"] == 3 and s["extract"]["completion_tokens"] == 2
    assert s["extract"]["models"] == ["mock"] and s["phrase"]["calls"] == 1


def test_mock_without_script_fails_loudly():
    with pytest.raises(LLMError):
        MockProvider().complete(MSGS, purpose="x")


# --- config ------------------------------------------------------------------------


def test_default_is_mock():
    assert provider_from_env({}).name == "mock"


PINNED = "gpt-4o-mini"


def test_openai_compatible_from_env():
    p = provider_from_env({"LLM_PROVIDER": "openai", "LLM_API_KEY": KEY, "LLM_MODEL": PINNED,
                           "LLM_BASE_URL": "https://llm.example.test/v1", "LLM_TIMEOUT_SECONDS": "5"})
    assert isinstance(p, OpenAICompatibleProvider) and p.model == PINNED and KEY not in repr(p)


@pytest.mark.parametrize("model", [None, "", "  "])
def test_live_mode_defaults_to_a_concrete_model_when_unset(model):
    env = {"LLM_PROVIDER": "openai", "LLM_API_KEY": KEY}
    if model is not None:
        env["LLM_MODEL"] = model
    p = provider_from_env(env)
    assert p.model == DEFAULT_MODEL and not p.model.endswith("/auto")


@pytest.mark.parametrize("model", ["vendor/auto", "openrouter/auto"])
def test_live_mode_refuses_router_aliases(model):
    with pytest.raises(ConfigError, match="pinned"):
        provider_from_env({"LLM_PROVIDER": "openai", "LLM_API_KEY": KEY, "LLM_MODEL": model})


@pytest.mark.parametrize("env", [{"LLM_PROVIDER": "openai"}, {"LLM_PROVIDER": "openai_compatible"},
                                 {"LLM_PROVIDER": "unknown-vendor"}])
def test_bad_config_raises_without_echoing_secrets(env):
    with pytest.raises(ConfigError):
        provider_from_env(env)


def test_read_env_file(tmp_path):
    f = tmp_path / ".env"
    f.write_text('# c\nA=1\nB="two"\n\nbad line\nC=x=y\n', encoding="utf-8")
    assert read_env_file(f) == {"A": "1", "B": "two", "C": "x=y"}
    assert read_env_file(tmp_path / "missing") == {}
