"""Build a provider from environment settings. Defaults to the mock: live calls are opt-in."""

from __future__ import annotations

import math
import os
from collections.abc import Mapping
from pathlib import Path

from .mock import MockProvider
from .openai_compat import OpenAICompatibleProvider
from .provider import LLMProvider

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"  # placeholder default; set LLM_MODEL to pin your own model


class ConfigError(ValueError):
    pass


def read_env_file(path: str | Path) -> dict[str, str]:
    """Minimal KEY=VALUE reader for a local ``.env``. Values are never logged."""
    out: dict[str, str] = {}
    p = Path(path)
    if not p.is_file():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        out[key.strip()] = value.strip().strip('"').strip("'")
    return out


def provider_from_env(env: Mapping[str, str] | None = None) -> LLMProvider:
    env = dict(os.environ if env is None else env)
    kind = env.get("LLM_PROVIDER", "mock").strip().lower()
    timeout = _timeout(env.get("LLM_TIMEOUT_SECONDS"))
    if kind == "mock":
        return MockProvider()
    if kind in ("openai", "openai_compatible"):
        key = env.get("LLM_API_KEY", "").strip()
        if not key:
            raise ConfigError("LLM_API_KEY is not set")
        if any(c.isspace() or ord(c) < 32 for c in key):
            raise ConfigError("LLM_API_KEY contains whitespace or control characters")
        # ADR-0006: live mode uses one concrete, pinned model id. Router aliases ("*/auto") can
        # switch models silently and invalidate live evidence, so they are refused.
        model = (env.get("LLM_MODEL") or "").strip() or DEFAULT_MODEL
        if model.endswith("/auto"):
            raise ConfigError("LLM_MODEL must be a pinned model, not a router alias (ADR-0006)")
        return OpenAICompatibleProvider(
            name="openai_compatible",
            base_url=(env.get("LLM_BASE_URL") or "").strip() or DEFAULT_BASE_URL,
            api_key=key,
            model=model,
            timeout_s=timeout,
        )
    raise ConfigError(f"unsupported LLM_PROVIDER: {kind!r} (expected mock | openai)")


def _timeout(raw: str | None) -> float:
    if raw is None or not raw.strip():
        return 20.0
    try:
        t = float(raw)
    except ValueError:
        raise ConfigError("LLM_TIMEOUT_SECONDS must be a number") from None
    if not (math.isfinite(t) and 0 < t <= 120):
        raise ConfigError("LLM_TIMEOUT_SECONDS must be in (0, 120]")
    return t
