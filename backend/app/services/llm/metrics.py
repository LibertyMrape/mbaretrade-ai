"""Token and latency accounting per purpose. Holds numbers only, never text."""

from __future__ import annotations

import itertools
import json
import logging
import threading
from collections import defaultdict
from dataclasses import dataclass, field

from .provider import ChatMessage, LLMError, LLMProvider, LLMResult

_log = logging.getLogger("mbaretrade.llm")
_MAX_LABEL_LEN = 100
_MAX_DISTINCT_MODELS = 64


def _sanitise_label(value: str, limit: int = _MAX_LABEL_LEN) -> str:
    """Strip control characters/newlines and bound length before recording or logging."""
    return "".join(itertools.islice((c for c in value if c.isprintable()), limit))


@dataclass
class PurposeStats:
    calls: int = 0
    failures: int = 0
    retries: int = 0  # extra transport attempts inside successful calls
    schema_failures: int = 0  # replies that failed validation (each repair round counts)
    model_mismatches: int = 0  # served model differed from pinned expected_model (ADR-0006)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latencies_ms: list[float] = field(default_factory=list)
    models: set[str] = field(default_factory=set)

    @property
    def p50_ms(self) -> float:
        return _percentile(self.latencies_ms, 0.5)

    @property
    def p95_ms(self) -> float:
        return _percentile(self.latencies_ms, 0.95)


class UsageMeter:
    def __init__(self) -> None:
        self.by_purpose: dict[str, PurposeStats] = defaultdict(PurposeStats)
        self._lock = threading.Lock()

    def record(
        self,
        purpose: str,
        result: LLMResult,
        *,
        expected_model: str | None = None,
    ) -> None:
        served = _sanitise_label(result.model)
        expected = _sanitise_label(expected_model) if expected_model else None
        mismatched = bool(expected and served != expected)
        with self._lock:
            s = self.by_purpose[purpose]
            s.calls += 1
            s.prompt_tokens += result.usage.prompt_tokens
            s.completion_tokens += result.usage.completion_tokens
            s.latencies_ms.append(result.latency_ms)
            if len(s.models) < _MAX_DISTINCT_MODELS or served in s.models:
                s.models.add(served)
            s.retries += max(0, result.attempts - 1)
            if mismatched:
                s.model_mismatches += 1
        if mismatched:
            payload = json.dumps(
                {
                    "event": "llm_model_mismatch",
                    "purpose": _sanitise_label(purpose),
                    "expected_model": expected,
                    "served_model": served,
                },
                separators=(",", ":"),
                ensure_ascii=True,
            )
            _log.warning("%s", payload)

    def record_schema_failure(self, purpose: str) -> None:
        with self._lock:
            self.by_purpose[purpose].schema_failures += 1

    def record_failure(self, purpose: str) -> None:
        with self._lock:
            s = self.by_purpose[purpose]
            s.calls += 1
            s.failures += 1

    def summary(self) -> dict[str, dict]:
        with self._lock:
            return {
                p: {
                    "calls": s.calls,
                    "failures": s.failures,
                    "retries": s.retries,
                    "schema_failures": s.schema_failures,
                    "model_mismatches": s.model_mismatches,
                    "prompt_tokens": s.prompt_tokens,
                    "completion_tokens": s.completion_tokens,
                    "p50_ms": round(s.p50_ms, 1),
                    "p95_ms": round(s.p95_ms, 1),
                    "models": sorted(s.models),
                }
                for p, s in self.by_purpose.items()
            }


class MeteredProvider:
    def __init__(self, inner: LLMProvider, meter: UsageMeter) -> None:
        self._inner = inner
        self.meter = meter
        self.name = inner.name

    def complete(self, messages: list[ChatMessage], *, purpose: str, **kwargs) -> LLMResult:
        try:
            result = self._inner.complete(messages, purpose=purpose, **kwargs)
        except LLMError:
            self.meter.record_failure(purpose)
            raise
        expected = getattr(self._inner, "model", None)
        self.meter.record(purpose, result, expected_model=expected if isinstance(expected, str) else None)
        return result


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
    return ordered[idx]
