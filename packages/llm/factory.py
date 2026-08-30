"""Factory for constructing allowlisted provider clients."""

from __future__ import annotations

from dataclasses import dataclass

from packages.llm.base import BaseLLMClient
from packages.llm.catalog import ModelSpec
from packages.llm.clients import (
    AnthropicClient,
    MockLLMClient,
    OllamaClient,
    OpenAIClient,
    OpenAICompatibleClient,
)
from packages.llm.exceptions import LLMConfigurationError


@dataclass(frozen=True)
class ProviderSettings:
    """Server-controlled provider credentials and endpoints.

    Parameters
    ----------
    openai_api_key
        OpenAI API credential.
    anthropic_api_key
        Anthropic API credential.
    ollama_base_url
        Trusted local Ollama endpoint.
    compatible_base_url
        Trusted OpenAI-compatible endpoint.
    compatible_api_key
        Optional credential for the compatible endpoint.
    request_timeout_s
        Provider request timeout in seconds.
    """

    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    ollama_base_url: str = "http://ollama:11434"
    compatible_base_url: str | None = None
    compatible_api_key: str | None = None
    request_timeout_s: float = 120.0


def create_llm_client(
    selection: ModelSpec,
    settings: ProviderSettings,
) -> BaseLLMClient:
    """Create the client for an allowlisted model.

    Parameters
    ----------
    selection
        Allowlisted provider/model pair.
    settings
        Server-controlled provider configuration.

    Returns
    -------
    BaseLLMClient
        Configured provider client.

    Raises
    ------
    LLMConfigurationError
        If the selected provider lacks required configuration.
    """
    if selection.provider == "openai":
        if not settings.openai_api_key:
            raise LLMConfigurationError("OpenAI is not configured on this deployment")
        return OpenAIClient(
            selection.model,
            settings.openai_api_key,
            settings.request_timeout_s,
        )

    if selection.provider == "anthropic":
        if not settings.anthropic_api_key:
            raise LLMConfigurationError("Anthropic is not configured on this deployment")
        return AnthropicClient(
            selection.model,
            settings.anthropic_api_key,
            settings.request_timeout_s,
        )

    if selection.provider == "ollama":
        return OllamaClient(
            selection.model,
            settings.ollama_base_url,
            settings.request_timeout_s,
        )

    if selection.provider == "openai_compatible":
        if not settings.compatible_base_url:
            raise LLMConfigurationError(
                "The OpenAI-compatible endpoint is not configured on this deployment"
            )
        return OpenAICompatibleClient(
            selection.model,
            settings.compatible_base_url,
            settings.compatible_api_key,
            settings.request_timeout_s,
        )

    if selection.provider == "mock":
        return MockLLMClient(selection.model)

    raise LLMConfigurationError(f"Unsupported LLM provider: {selection.provider!r}")
