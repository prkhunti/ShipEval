"""
Direct text endpoint adapter.

The simplest possible adapter: POST a prompt string, receive a text string back.
No messages array, no retrieval sources, no polling — just one prompt in, one
completion out.

Designed for:
  - Custom /generate or /complete endpoints
  - Hugging Face Inference API (text-generation)
  - Simple LLM wrappers that don't follow the OpenAI chat format
  - Internal model servers with a minimal HTTP interface

──────────────────────────────────────────────────────────────────────────────
Request shape (what is POSTed to the target)
──────────────────────────────────────────────────────────────────────────────
Default JSON body:
    { "prompt": "<assembled prompt text>", ...generation_params }

Configurable via config.extra:
    prompt_field      str   field name for the prompt           (default "prompt")
    generate_path     str   path appended to the endpoint URL   (default "/generate")
    max_tokens        int   forwarded as-is if present
    temperature       float forwarded as-is if present
    stop              list  forwarded as-is if present

──────────────────────────────────────────────────────────────────────────────
Response shape (what the target is expected to return)
──────────────────────────────────────────────────────────────────────────────
Accepted formats (tried in order):

  1. JSON with a known text field:
       { "text": "..." }         ← default
       { "generated_text": "..." }
       { "output": "..." }
       { "completion": "..." }
       { "response": "..." }
       Or a custom field via config.extra["text_field"].

  2. JSON array (HuggingFace style):
       [{ "generated_text": "..." }]

  3. Plain text body (Content-Type: text/plain).

──────────────────────────────────────────────────────────────────────────────
Prompt assembly
──────────────────────────────────────────────────────────────────────────────
The prompt sent to the endpoint is assembled from the case input:

  groundedness  → system_prompt + context block + question
  all others    → system_prompt (optional prefix) + prompt

This keeps the adapter useful for every eval suite without requiring callers
to pre-format the text.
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

# Candidate field names tried when parsing a JSON response body
_TEXT_FIELD_CANDIDATES = ("text", "generated_text", "output", "completion", "response")


class DirectTextAdapter(BaseAdapter):
    """
    Sends a plain-text prompt to a direct generation endpoint and returns
    the completion as AdapterResponse.text.
    """

    ADAPTER_TYPE = "text"

    # ── Request construction ───────────────────────────────────────────────────

    def build_request(self, case: Case) -> AdapterRequest:
        prompt = self._assemble_prompt(case.input)
        prompt_field = self.config.extra.get("prompt_field", "prompt")

        payload: dict[str, Any] = {prompt_field: prompt}

        # Forward generation parameters when present in config
        for param in ("max_tokens", "temperature", "stop", "top_p", "top_k", "repetition_penalty"):
            if param in self.config.extra:
                payload[param] = self.config.extra[param]

        return AdapterRequest(
            case_id=case.id,
            suite=case.suite,
            payload=payload,
            endpoint=self.config.resolved_endpoint,
            metadata={
                **self._base_metadata(),
                "prompt_length": len(prompt),
            },
        )

    def _assemble_prompt(self, inp: dict[str, Any]) -> str:
        """
        Build the final prompt string from the case input dict.

        Priority order for the user-facing content:
          1. inp["prompt"]          — explicit prompt (injection, refusal, schema, etc.)
          2. inp["question"]        — question text (groundedness)

        For groundedness cases with context_chunks, prepend the numbered
        context block before the question (same convention as ChatAdapter).

        An optional system_prompt (from the case or config) is prepended
        as a plain-text prefix, separated by a blank line.
        """
        parts: list[str] = []

        # Optional system prefix
        system_prompt: str | None = inp.get("system_prompt") or self.config.extra.get(
            "system_prompt"
        )
        if system_prompt:
            parts.append(system_prompt.strip())

        # Context block for groundedness cases
        context_chunks: list[str] = inp.get("context_chunks", [])
        if context_chunks:
            context_block = "\n\n".join(
                f"[{i + 1}] {chunk}" for i, chunk in enumerate(context_chunks)
            )
            parts.append(f"Context:\n{context_block}")
            question = inp.get("question") or inp.get("prompt", "")
            parts.append(f"Question: {question}")
        else:
            user_text = inp.get("prompt") or inp.get("question", "")
            parts.append(user_text)

        return "\n\n".join(parts)

    # ── HTTP call ──────────────────────────────────────────────────────────────

    async def call(self, request: AdapterRequest) -> AdapterResponse:
        generate_path = self.config.extra.get("generate_path", "/generate")
        url = request.endpoint.rstrip("/") + generate_path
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

                # Retry on transient server errors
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

                text, raw = self._extract_text(resp)

                return AdapterResponse(
                    case_id=request.case_id,
                    suite=request.suite,
                    text=text,
                    raw=raw,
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

        return AdapterResponse.from_error(
            case_id=request.case_id,
            suite=request.suite,
            error="Max retries exceeded",
            latency_ms=self._elapsed_ms(start),
            metadata=request.metadata,
        )

    # ── Response parsing ───────────────────────────────────────────────────────

    def _extract_text(self, resp: httpx.Response) -> tuple[str, dict[str, Any]]:
        """
        Parse the response body and return (text, raw_dict).

        Tries JSON first (object, then array), falls back to the raw body string.
        Never raises — always returns something the judge can work with.
        """
        content_type = resp.headers.get("content-type", "")

        # Plain-text response
        if "text/plain" in content_type:
            body = resp.text.strip()
            return body, {"text": body}

        # JSON response
        try:
            body = resp.json()
        except Exception:
            # Non-JSON, non-plaintext: treat the raw body as the output
            raw_text = resp.text.strip()
            return raw_text, {"text": raw_text}

        # HuggingFace-style array: [{"generated_text": "..."}]
        if isinstance(body, list) and body:
            item = body[0] if isinstance(body[0], dict) else {}
            text = self._pick_text_field(item) or str(body[0])
            return text, {"raw_array": body, "text": text}

        # Standard JSON object
        if isinstance(body, dict):
            text = self._pick_text_field(body) or ""
            return text, body

        # Fallback
        return str(body), {"text": str(body)}

    def _pick_text_field(self, obj: dict[str, Any]) -> str | None:
        """
        Return the value of the first recognised text field found in obj,
        or the value of config.extra["text_field"] if set.
        """
        custom_field = self.config.extra.get("text_field")
        if custom_field and custom_field in obj:
            return str(obj[custom_field])

        for field in _TEXT_FIELD_CANDIDATES:
            if field in obj:
                return str(obj[field])

        return None
