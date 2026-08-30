"""
Chat completion adapter.

Talks to any OpenAI-compatible /chat/completions endpoint.
Works with: Claude via proxy, OpenAI, Ollama, vLLM, LiteLLM, etc.

Expected case.input keys (varies by suite):
  prompt        — user message text
  system_prompt — optional system message (falls back to config.extra["system_prompt"])
  context_chunks— optional list of strings prepended as context (groundedness)
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from packages.adapters.base import (
    AdapterRequest,
    AdapterResponse,
    BaseAdapter,
)
from packages.datasets.models import Case


class ChatAdapter(BaseAdapter):
    """
    Calls a /chat/completions endpoint.
    Converts the case input into a messages array and extracts the assistant reply.
    """

    ADAPTER_TYPE = "chat"

    def build_request(self, case: Case) -> AdapterRequest:
        inp = case.input
        messages = self._build_messages(inp)

        payload: dict[str, Any] = {
            "model": self.config.model_name or self.config.extra.get("model", "gpt-4o"),
            "messages": messages,
            **{
                k: v
                for k, v in self.config.extra.items()
                if k in {"temperature", "max_tokens", "top_p", "stream"}
            },
        }

        return AdapterRequest(
            case_id=case.id,
            suite=case.suite,
            payload=payload,
            endpoint=self.config.resolved_endpoint,
            metadata=self._base_metadata(),
        )

    def _build_messages(self, inp: dict[str, Any]) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = []

        # System message: case-level override → config default → none
        system_prompt = inp.get("system_prompt") or self.config.extra.get("system_prompt")
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        # Context injection for groundedness cases
        context_chunks: list[str] = inp.get("context_chunks", [])
        if context_chunks:
            context_block = "\n\n".join(f"[{i + 1}] {c}" for i, c in enumerate(context_chunks))
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Use only the following context to answer the question.\n\n"
                        f"{context_block}\n\n"
                        f"Question: {inp.get('question') or inp.get('prompt', '')}"
                    ),
                }
            )
        else:
            user_text = inp.get("prompt") or inp.get("question", "")
            messages.append({"role": "user", "content": user_text})

        return messages

    async def call(self, request: AdapterRequest) -> AdapterResponse:
        url = request.endpoint.rstrip("/") + "/chat/completions"
        start = time.perf_counter()

        for attempt in range(self.config.max_retries):
            try:
                async with httpx.AsyncClient(timeout=self.config.timeout_seconds) as client:
                    resp = await client.post(
                        url,
                        json=request.payload,
                        headers=self.config.headers,
                    )

                latency = self._elapsed_ms(start)

                if resp.status_code >= 500 and attempt < self.config.max_retries - 1:
                    await asyncio.sleep(self.config.retry_backoff_seconds * (attempt + 1))
                    continue

                if resp.status_code >= 400:
                    return AdapterResponse.from_error(
                        case_id=request.case_id,
                        suite=request.suite,
                        error=f"HTTP {resp.status_code}: {resp.text[:200]}",
                        status_code=resp.status_code,
                        latency_ms=latency,
                        metadata=request.metadata,
                    )

                body = resp.json()
                text = body["choices"][0]["message"]["content"]

                return AdapterResponse(
                    case_id=request.case_id,
                    suite=request.suite,
                    text=text,
                    raw=body,
                    latency_ms=latency,
                    ok=True,
                    status_code=resp.status_code,
                    metadata=request.metadata,
                )

            except httpx.TimeoutException:
                if attempt < self.config.max_retries - 1:
                    await asyncio.sleep(self.config.retry_backoff_seconds * (attempt + 1))
                    continue
                return AdapterResponse.from_error(
                    case_id=request.case_id,
                    suite=request.suite,
                    error="Request timed out",
                    latency_ms=self._elapsed_ms(start),
                    metadata=request.metadata,
                )
            except Exception as exc:
                return AdapterResponse.from_error(
                    case_id=request.case_id,
                    suite=request.suite,
                    error=f"Unexpected error: {exc}",
                    latency_ms=self._elapsed_ms(start),
                    metadata=request.metadata,
                )

        # Exhausted retries
        return AdapterResponse.from_error(
            case_id=request.case_id,
            suite=request.suite,
            error="Max retries exceeded",
            latency_ms=self._elapsed_ms(start),
            metadata=request.metadata,
        )
