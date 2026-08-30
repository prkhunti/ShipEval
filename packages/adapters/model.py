"""Provider-neutral adapter for evaluating a directly hosted chat model."""

from __future__ import annotations

import json
from typing import Any

from packages.adapters.base import (
    AdapterConfig,
    AdapterRequest,
    AdapterResponse,
    BaseAdapter,
)
from packages.datasets.models import Case
from packages.llm.base import BaseLLMClient


class ModelAdapter(BaseAdapter):
    """Run evaluation cases through an injected provider-neutral LLM client.

    Parameters
    ----------
    config
        Registered system and version configuration.
    client
        Server-configured provider client. Credentials never enter the case
        payload or database model.
    """

    ADAPTER_TYPE = "model"

    def __init__(self, config: AdapterConfig, client: BaseLLMClient) -> None:
        super().__init__(config)
        self._client = client

    def build_request(self, case: Case) -> AdapterRequest:
        """Translate a case into a normalized chat request."""
        messages = self._build_messages(case.input)
        return AdapterRequest(
            case_id=case.id,
            suite=case.suite,
            payload={
                "messages": messages,
                "temperature": float(self.config.extra.get("temperature", 0.0)),
                "max_tokens": int(self.config.extra.get("max_tokens", 1024)),
            },
            endpoint=self._client.provider,
            metadata={
                **self._base_metadata(),
                "provider": self._client.provider,
                "qualified_model": f"{self._client.provider}::{self._client.model}",
            },
        )

    async def call(self, request: AdapterRequest) -> AdapterResponse:
        """Call the configured provider and normalize its response."""
        try:
            result = await self._client.complete(
                request.payload["messages"],
                temperature=request.payload["temperature"],
                max_tokens=request.payload["max_tokens"],
            )
        except Exception as exc:
            return AdapterResponse.from_error(
                case_id=request.case_id,
                suite=request.suite,
                error=str(exc),
                metadata=request.metadata,
            )

        raw: dict[str, Any] = {"text": result.text}
        try:
            parsed = json.loads(result.text)
            if isinstance(parsed, dict):
                raw = parsed
        except (json.JSONDecodeError, TypeError):
            pass

        return AdapterResponse(
            case_id=request.case_id,
            suite=request.suite,
            text=result.text,
            raw=raw,
            latency_ms=float(result.latency_ms),
            ok=True,
            metadata={
                **request.metadata,
                "provider": result.provider,
                "model": result.model,
                "qualified_model": result.qualified_model,
                "prompt_tokens": result.prompt_tokens,
                "completion_tokens": result.completion_tokens,
            },
        )

    async def aclose(self) -> None:
        """Close the underlying provider client."""
        await self._client.aclose()

    def _build_messages(self, input_data: dict[str, Any]) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = []
        system_prompt = input_data.get("system_prompt") or self.config.extra.get("system_prompt")
        if system_prompt:
            messages.append({"role": "system", "content": str(system_prompt)})

        context_chunks = input_data.get("context_chunks", [])
        if context_chunks:
            context = "\n\n".join(
                f"[{index + 1}] {chunk}" for index, chunk in enumerate(context_chunks)
            )
            question = input_data.get("question") or input_data.get("prompt", "")
            user_text = (
                "Use only the following context to answer the question.\n\n"
                f"{context}\n\nQuestion: {question}"
            )
        else:
            user_text = input_data.get("prompt") or input_data.get("question", "")
        messages.append({"role": "user", "content": str(user_text)})
        return messages
