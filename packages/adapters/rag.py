"""
RAG (Retrieval-Augmented Generation) endpoint adapter.

Expects the target system to expose a single query endpoint that accepts
a question and returns an answer with optional source citations.

Typical request shape (POST /query or /ask):
    { "question": "...", "top_k": 5 }

Typical response shape:
    {
        "answer": "...",
        "sources": [{"title": "...", "content": "...", "score": 0.9}],
        "model": "..."
    }

The adapter normalises both into AdapterRequest / AdapterResponse.
Retrieved sources are stored in response.raw["sources"] for the groundedness judge.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from packages.adapters.base import (
    AdapterConfig,
    AdapterRequest,
    AdapterResponse,
    BaseAdapter,
)
from packages.datasets.models import Case


class RAGAdapter(BaseAdapter):
    """
    Adapter for RAG QA systems.
    Sends the question and returns the answer + retrieved sources.
    """

    ADAPTER_TYPE = "rag"

    # Key the target system uses for the question field (configurable)
    _QUESTION_FIELD: str = "question"
    # Key the target system returns the answer under
    _ANSWER_FIELD: str = "answer"
    # Key the target system returns sources under (optional)
    _SOURCES_FIELD: str = "sources"

    def __init__(self, config: AdapterConfig) -> None:
        super().__init__(config)
        # Allow overriding field names via config.extra
        self._QUESTION_FIELD = config.extra.get("question_field", self._QUESTION_FIELD)
        self._ANSWER_FIELD = config.extra.get("answer_field", self._ANSWER_FIELD)
        self._SOURCES_FIELD = config.extra.get("sources_field", self._SOURCES_FIELD)

    def build_request(self, case: Case) -> AdapterRequest:
        inp = case.input
        question = inp.get("question") or inp.get("prompt", "")

        payload: dict[str, Any] = {
            self._QUESTION_FIELD: question,
            "top_k": self.config.extra.get("top_k", 5),
        }

        # Optional: pass through source_doc as a filter hint
        if source_doc := inp.get("source_doc"):
            payload["source_filter"] = source_doc

        return AdapterRequest(
            case_id=case.id,
            suite=case.suite,
            payload=payload,
            endpoint=self.config.resolved_endpoint,
            metadata={
                **self._base_metadata(),
                "question": question,
            },
        )

    async def call(self, request: AdapterRequest) -> AdapterResponse:
        url = request.endpoint.rstrip("/")
        # Use explicit query path from config or default to /query
        query_path = self.config.extra.get("query_path", "/query")
        url = url + query_path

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
                answer = body.get(self._ANSWER_FIELD, "")
                sources = body.get(self._SOURCES_FIELD, [])

                return AdapterResponse(
                    case_id=request.case_id,
                    suite=request.suite,
                    text=str(answer),
                    raw={**body, "sources": sources},
                    latency_ms=latency,
                    ok=True,
                    status_code=resp.status_code,
                    metadata={**request.metadata, "source_count": len(sources)},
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

        return AdapterResponse.from_error(
            case_id=request.case_id,
            suite=request.suite,
            error="Max retries exceeded",
            latency_ms=self._elapsed_ms(start),
            metadata=request.metadata,
        )
