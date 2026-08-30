"""Provider-neutral LLM clients, catalog, and factory."""

from packages.llm.base import BaseLLMClient, ChatMessage, LLMResponse
from packages.llm.catalog import (
    SUPPORTED_PROVIDERS,
    ModelCatalog,
    ModelSpec,
    parse_model_specs,
)
from packages.llm.exceptions import (
    LLMConfigurationError,
    LLMError,
    LLMInvalidResponseError,
    LLMProviderError,
)
from packages.llm.factory import ProviderSettings, create_llm_client

__all__ = [
    "BaseLLMClient",
    "ChatMessage",
    "LLMConfigurationError",
    "LLMError",
    "LLMInvalidResponseError",
    "LLMProviderError",
    "LLMResponse",
    "ModelCatalog",
    "ModelSpec",
    "ProviderSettings",
    "SUPPORTED_PROVIDERS",
    "create_llm_client",
    "parse_model_specs",
]
