"""LLM provider contract (M3-1).

The LLM *recommends*, the deterministic core *authorises* (ADR-0001). Providers only
move text. They never see the reservation price, and nothing they return is trusted
until it has passed schema validation (see ``structured.py``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str
    # True for text quoted verbatim from the opponent. It is untrusted data, and the secret
    # guard skips it: refusing on it would let the opponent probe for the limit (oracle).
    from_opponent: bool = False

    def __post_init__(self) -> None:
        if self.role not in ("system", "user", "assistant"):
            raise ValueError(f"invalid chat role: {self.role!r}")
        if not isinstance(self.content, str):
            raise TypeError("content must be text")


@dataclass(frozen=True)
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass(frozen=True)
class LLMResult:
    text: str
    model: str  # the model that actually served the call (routers may substitute)
    usage: Usage = field(default_factory=Usage)
    latency_ms: float = 0.0
    attempts: int = 1


class LLMError(RuntimeError):
    """Base class. Messages are safe to log: they never include prompts, keys or limits."""


class LLMTimeoutError(LLMError):
    pass


class LLMTransportError(LLMError):
    """Network failure, non-2xx status, or an unreadable response envelope."""


class LLMSchemaError(LLMError):
    """The model answered, but not in the required structure."""


class LLMPromptRejected(LLMError):
    """A guard refused to send the prompt (e.g. it contained the reservation price)."""


class LLMProvider(Protocol):
    name: str

    def complete(
        self,
        messages: list[ChatMessage],
        *,
        purpose: str,
        max_tokens: int = 400,
        temperature: float = 0.0,
        json_mode: bool = False,
    ) -> LLMResult:
        """Return one completion or raise an ``LLMError``. ``purpose`` labels metrics."""
        ...
