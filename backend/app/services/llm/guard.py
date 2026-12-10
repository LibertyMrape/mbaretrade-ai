"""Outbound prompt guard: a second line of defence behind ADR-0001.

Prompts are built from public data only, so this should never fire. If a bug ever puts
the reservation price into a prompt, the call is refused before any byte leaves.
"""

from __future__ import annotations

from decimal import Decimal

from app.domain.trading.brief import ReservationPrice
from app.security.redaction import mentions_secret

from .provider import ChatMessage, LLMPromptRejected, LLMProvider, LLMResult


class SecretGuardedProvider:
    def __init__(self, inner: LLMProvider, reservation: ReservationPrice, allowed: set[Decimal] | None = None) -> None:
        self._inner = inner
        self._reservation = reservation
        self._allowed = set(allowed or ())
        self.name = inner.name

    def __repr__(self) -> str:
        return f"SecretGuardedProvider({self._inner!r})"

    def complete(self, messages: list[ChatMessage], *, purpose: str, **kwargs) -> LLMResult:
        for m in messages:
            if m.from_opponent:
                continue  # the opponent's own words reveal nothing of ours; see ChatMessage
            if mentions_secret(m.content, self._reservation, self._allowed):
                raise LLMPromptRejected(f"prompt for {purpose!r} refused by secret guard")
        return self._inner.complete(messages, purpose=purpose, **kwargs)
