"""Deterministic mock provider for tests and offline runs. Mock results are not live evidence."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable

from .provider import ChatMessage, LLMError, LLMResult, Usage

Responder = Callable[[list[ChatMessage], str], "str | LLMError"]


class MockProvider:
    """Replies from a script (queue of strings/errors) or a responder function.

    Every call is recorded in ``calls`` so tests can assert what would have been sent.
    """

    name = "mock"

    def __init__(self, script: Iterable[str | LLMError] = (), responder: Responder | None = None) -> None:
        self._script: deque[str | LLMError] = deque(script)
        self._responder = responder
        self.calls: list[tuple[str, list[ChatMessage]]] = []

    def complete(
        self,
        messages: list[ChatMessage],
        *,
        purpose: str,
        max_tokens: int = 400,
        temperature: float = 0.0,
        json_mode: bool = False,
    ) -> LLMResult:
        self.calls.append((purpose, list(messages)))
        if self._script:
            reply = self._script.popleft()
        elif self._responder is not None:
            reply = self._responder(list(messages), purpose)
        else:
            raise LLMError("mock provider has no scripted reply")
        if isinstance(reply, LLMError):
            raise reply
        prompt_tokens = sum(len(m.content.split()) for m in messages)
        return LLMResult(
            text=reply,
            model="mock",
            usage=Usage(prompt_tokens=prompt_tokens, completion_tokens=len(reply.split())),
            latency_ms=0.0,
        )
