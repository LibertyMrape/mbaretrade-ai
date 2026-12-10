"""LLM services (M3). Language only: no price decisions, no access to the reservation price."""

from .config import ConfigError, provider_from_env, read_env_file
from .guard import SecretGuardedProvider
from .metrics import MeteredProvider, UsageMeter
from .mock import MockProvider
from .openai_compat import OpenAICompatibleProvider
from .provider import (
    ChatMessage,
    LLMError,
    LLMPromptRejected,
    LLMProvider,
    LLMResult,
    LLMSchemaError,
    LLMTimeoutError,
    LLMTransportError,
    Usage,
)
from .structured import Extraction, Intent, complete_structured, validate_extraction

__all__ = [
    "ChatMessage",
    "ConfigError",
    "Extraction",
    "Intent",
    "LLMError",
    "LLMPromptRejected",
    "LLMProvider",
    "LLMResult",
    "LLMSchemaError",
    "LLMTimeoutError",
    "LLMTransportError",
    "MeteredProvider",
    "MockProvider",
    "OpenAICompatibleProvider",
    "SecretGuardedProvider",
    "Usage",
    "UsageMeter",
    "complete_structured",
    "provider_from_env",
    "read_env_file",
    "validate_extraction",
]
