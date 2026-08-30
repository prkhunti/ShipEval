"""Provider-neutral interfaces and normalized response metadata."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TypeVar

from pydantic import BaseModel

StructuredT = TypeVar("StructuredT", bound=BaseModel)
ChatMessage = dict[str, str]


@dataclass(frozen=True)
class LLMResponse:
    """Normalized response returned by every model provider.

    Parameters
    ----------
    text
        Assistant text returned by the provider.
    provider
        Stable provider identifier.
    model
        Provider-specific model identifier.
    prompt_tokens
        Input token count, or zero when unavailable.
    completion_tokens
        Output token count, or zero when unavailable.
    latency_ms
        End-to-end provider latency in milliseconds.
    """

    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0

    @property
    def qualified_model(self) -> str:
        """Return an audit-friendly ``provider::model`` identifier."""
        return f"{self.provider}::{self.model}"


class BaseLLMClient(ABC):
    """Common asynchronous contract implemented by every provider client."""

    def __init__(self, provider: str, model: str) -> None:
        self._provider = provider
        self._model = model

    @property
    def provider(self) -> str:
        """Return the stable provider identifier."""
        return self._provider

    @property
    def model(self) -> str:
        """Return the provider-specific model identifier."""
        return self._model

    async def aclose(self) -> None:
        """Release provider resources when the client owns a connection pool."""

    @abstractmethod
    async def complete(
        self,
        messages: list[ChatMessage],
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        """Generate a plain-text chat completion."""

    @abstractmethod
    async def complete_structured(
        self,
        messages: list[ChatMessage],
        schema: type[StructuredT],
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> tuple[StructuredT, LLMResponse]:
        """Generate and validate a response against a Pydantic schema."""
