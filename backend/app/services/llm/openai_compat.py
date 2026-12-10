"""Adapter for OpenAI-compatible ``/chat/completions`` APIs (OpenAI or any compatible server).

Stdlib only (no SDK dependency). The HTTP call goes through an injectable ``transport``
so tests never touch the network.

Retry policy: timeouts, connection drops, 429 and 5xx are retried with exponential
backoff (``Retry-After`` honoured up to a cap); other 4xx are final. A total
``deadline_s`` bounds the whole call, including retries and sleeps.
"""

from __future__ import annotations

import http.client
import itertools
import json
import math
import socket
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field

from .provider import (
    ChatMessage,
    LLMError,
    LLMResult,
    LLMTimeoutError,
    LLMTransportError,
    Usage,
)

MAX_RETRY_AFTER_S = 5.0


@dataclass(frozen=True)
class HttpResponse:
    status: int
    body: bytes
    headers: dict[str, str] = field(default_factory=dict)


Transport = Callable[[str, dict[str, str], bytes, float], HttpResponse]


class LLMConnectionError(LLMTransportError):
    """Connection dropped or reset; retryable."""


class _RetryableStatus(LLMTransportError):
    def __init__(self, msg: str, retry_after: float | None) -> None:
        super().__init__(msg)
        self.retry_after = retry_after


class _ApiKey:
    """Holds the credential so it never appears in vars(), repr or traceback locals as text."""

    __slots__ = ("_v",)

    def __init__(self, value: str) -> None:
        self._v = value

    def bearer(self) -> str:
        return f"Bearer {self._v}"

    def __repr__(self) -> str:
        return "<redacted>"

    __str__ = __repr__

    def __reduce__(self):
        raise TypeError("credential cannot be serialised")


def urllib_transport(url: str, headers: dict[str, str], body: bytes, timeout: float) -> HttpResponse:
    """Real HTTP. Every failure is mapped to an ``LLMError`` with a fixed, value-free message."""
    try:
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (https enforced in config)
            return HttpResponse(resp.status, resp.read(), {k.lower(): v for k, v in resp.headers.items()})
    except urllib.error.HTTPError as e:
        try:
            body_out = e.read() if e.fp else b""
        except Exception:  # noqa: BLE001
            body_out = b""
        hdrs = {k.lower(): v for k, v in e.headers.items()} if e.headers else {}
        return HttpResponse(e.code, body_out, hdrs)
    except TimeoutError:
        raise LLMTimeoutError("request timed out") from None
    except urllib.error.URLError as e:
        if isinstance(e.reason, (TimeoutError, socket.timeout)):
            raise LLMTimeoutError("request timed out") from None
        raise LLMConnectionError(f"network error: {type(e.reason).__name__}") from None
    except (http.client.HTTPException, OSError) as e:  # RemoteDisconnected, reset, IncompleteRead, SSL
        raise LLMConnectionError(f"network error: {type(e).__name__}") from None
    except ValueError:  # e.g. invalid header value; the message would contain the header, so drop it
        raise LLMTransportError("request could not be built") from None


class OpenAICompatibleProvider:
    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        timeout_s: float = 20.0,
        deadline_s: float = 45.0,
        max_retries: int = 2,
        backoff_s: float = 0.5,
        transport: Transport = urllib_transport,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not base_url.startswith("https://"):
            raise ValueError("base_url must use https")
        if not api_key or any(c.isspace() or ord(c) < 32 for c in api_key):
            raise ValueError("api_key is missing or contains whitespace/control characters")
        if not model:
            raise ValueError("model is required")
        for label, v in (("timeout_s", timeout_s), ("deadline_s", deadline_s)):
            if not (isinstance(v, (int, float)) and math.isfinite(v) and v > 0):
                raise ValueError(f"{label} must be a positive finite number")
        if not isinstance(max_retries, int) or max_retries < 0:
            raise ValueError("max_retries must be a non-negative integer")
        self.name = name
        self.model = model
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._key = _ApiKey(api_key)
        self._timeout = float(timeout_s)
        self._deadline = float(deadline_s)
        self._max_retries = max_retries
        self._backoff = backoff_s
        self._transport = transport
        self._sleep = sleep
        self._clock = clock

    def __repr__(self) -> str:
        return f"OpenAICompatibleProvider(name={self.name!r}, model={self.model!r}, api_key=<redacted>)"

    def __reduce__(self):
        raise TypeError("provider holds a credential and cannot be serialised")

    def _send(self, body: bytes, timeout: float) -> HttpResponse:
        return self._transport(
            self._url,
            {"Authorization": self._key.bearer(), "Content-Type": "application/json", "Accept": "application/json"},
            body,
            timeout,
        )

    def complete(
        self,
        messages: list[ChatMessage],
        *,
        purpose: str,
        max_tokens: int = 400,
        temperature: float = 0.0,
        json_mode: bool = False,
    ) -> LLMResult:
        payload: dict = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        body = json.dumps(payload).encode("utf-8")

        start = self._clock()
        last: LLMError = LLMTimeoutError("deadline exceeded before first attempt")
        for attempt in range(1, self._max_retries + 2):
            remaining = self._deadline - (self._clock() - start)
            if remaining <= 0:
                raise LLMTimeoutError(f"{self.name} call exceeded its {self._deadline}s deadline")
            wait: float | None = None
            try:
                resp = self._send(body, min(self._timeout, remaining))
                if resp.status == 429 or resp.status >= 500:
                    raise _RetryableStatus(f"{self.name} returned HTTP {resp.status}", _retry_after(resp.headers))
                if resp.status != 200:
                    raise LLMTransportError(f"{self.name} returned HTTP {resp.status}")
                text, served, usage = self._parse(resp.body)
                return LLMResult(text, served, usage, (self._clock() - start) * 1000, attempt)
            except _RetryableStatus as e:
                last, wait = LLMTransportError(str(e)), e.retry_after
            except (LLMTimeoutError, LLMConnectionError) as e:
                last = e
            if attempt > self._max_retries:
                break
            delay = wait if wait is not None else self._backoff * (2 ** (attempt - 1))
            if self._clock() - start + delay >= self._deadline:
                break
            self._sleep(delay)
        raise last

    def _parse(self, raw: bytes) -> tuple[str, str, Usage]:
        try:
            data = json.loads(raw)
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError, RecursionError):
            raise LLMTransportError(f"{self.name} returned an unreadable response") from None
        if not isinstance(content, str):
            raise LLMTransportError(f"{self.name} returned no text content")
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        raw_served = data.get("model") if isinstance(data.get("model"), str) else self.model
        served = _sanitise_model(raw_served)
        return content, served, Usage(_int(usage.get("prompt_tokens")), _int(usage.get("completion_tokens")))


def _sanitise_model(value: str, limit: int = 100) -> str:
    """Strip control characters/newlines and cap length so upstream values cannot forge log lines."""
    return "".join(itertools.islice((c for c in value if c.isprintable()), limit))


def _retry_after(headers: dict[str, str]) -> float | None:
    raw = headers.get("retry-after")
    try:
        v = float(raw) if raw is not None else None
    except ValueError:
        return None
    if v is None or not math.isfinite(v) or v < 0:
        return None
    return min(v, MAX_RETRY_AFTER_S)


def _int(v: object) -> int:
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0
