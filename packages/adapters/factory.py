"""
Adapter factory.

Maps a system type string to the correct adapter class and constructs it
from an AdapterConfig. The eval runner calls build_adapter() — it never
imports individual adapter classes directly.
"""

from __future__ import annotations

from packages.adapters.agent import AgentAdapter
from packages.adapters.base import AdapterConfig, BaseAdapter
from packages.adapters.chat import ChatAdapter
from packages.adapters.model import ModelAdapter
from packages.adapters.rag import RAGAdapter
from packages.adapters.text import DirectTextAdapter
from packages.llm.base import BaseLLMClient

# Registry: system type → adapter class
_REGISTRY: dict[str, type[BaseAdapter]] = {
    "text": DirectTextAdapter,  # raw prompt → raw text (simplest adapter)
    "model": ChatAdapter,  # OpenAI-compatible /chat/completions
    "rag": RAGAdapter,  # RAG QA endpoint with source retrieval
    "agent": AgentAdapter,  # agent / workflow endpoint (sync or async poll)
    "tool_calling": AgentAdapter,  # tool-calling systems use the agent adapter in sync mode
    "custom": DirectTextAdapter,  # fallback to direct text for unknown shapes
}


def build_adapter(
    config: AdapterConfig,
    llm_client: BaseLLMClient | None = None,
) -> BaseAdapter:
    """
    Instantiate the correct adapter for the given system type.

    Raises ValueError for unknown system types so the runner can surface
    a clear error instead of a cryptic AttributeError later.
    """
    if config.system_type == "model" and llm_client is not None:
        return ModelAdapter(config, llm_client)

    adapter_cls = _REGISTRY.get(config.system_type)
    if adapter_cls is None:
        known = sorted(_REGISTRY.keys())
        raise ValueError(
            f"No adapter registered for system type '{config.system_type}'. Known types: {known}"
        )
    return adapter_cls(config)


def registered_types() -> list[str]:
    """Return the list of supported system types."""
    return sorted(_REGISTRY.keys())
