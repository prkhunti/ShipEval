"""LLM provider and configuration exceptions."""

from __future__ import annotations


class LLMError(RuntimeError):
    """Base exception for provider-neutral LLM failures."""


class LLMConfigurationError(LLMError):
    """Raised when a provider or model is not safely configured."""


class LLMProviderError(LLMError):
    """Raised when a provider cannot complete a request."""


class LLMInvalidResponseError(LLMError):
    """Raised when a provider response violates the requested contract."""
