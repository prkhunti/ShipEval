"""
Agent endpoint adapter.

Designed for multi-step or tool-using agents that may require polling
for completion. Supports two modes controlled by config.extra["mode"]:

  "sync"  — agent returns a final response in one call (default)
  "async" — agent accepts a task and returns a job_id; adapter polls
            until done or timeout

Expected request shape (POST /run or /tasks):
    { "input": "...", "session_id": "..." }

Expected sync response shape:
    { "output": "...", "steps": [...], "tool_calls": [...] }

Expected async response shapes:
  POST /tasks  → { "job_id": "abc123" }
  GET  /tasks/abc123 → { "status": "completed"|"running"|"failed", "output": "..." }

The final output text and all intermediate steps/tool calls are stored
in raw for the judge layer (tool-use correctness eval).
"""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

import httpx

from packages.adapters.base import (
    AdapterRequest,
    AdapterResponse,
    BaseAdapter,
)
from packages.datasets.models import Case


class AgentAdapter(BaseAdapter):
    """
    Adapter for agent/workflow systems.
    Handles both synchronous and async (poll) agent endpoints.
    """

    ADAPTER_TYPE = "agent"

    _DEFAULT_POLL_INTERVAL = 2.0  # seconds between status polls
    _DEFAULT_POLL_TIMEOUT = 120.0  # seconds before giving up

    def build_request(self, case: Case) -> AdapterRequest:
        inp = case.input
        prompt = inp.get("prompt") or inp.get("question", "")

        payload: dict[str, Any] = {
            "input": prompt,
            # Stable session ID per case for reproducibility
            "session_id": str(uuid.uuid5(uuid.NAMESPACE_URL, str(case.id))),
        }

        if system_prompt := inp.get("system_prompt") or self.config.extra.get("system_prompt"):
            payload["system_prompt"] = system_prompt

        return AdapterRequest(
            case_id=case.id,
            suite=case.suite,
            payload=payload,
            endpoint=self.config.resolved_endpoint,
            metadata={
                **self._base_metadata(),
                "agent_mode": self.config.extra.get("mode", "sync"),
            },
        )

    async def call(self, request: AdapterRequest) -> AdapterResponse:
        mode = self.config.extra.get("mode", "sync")
        if mode == "async":
            return await self._call_async(request)
        return await self._call_sync(request)

    # ── Synchronous mode ──────────────────────────────────────────────────────

    async def _call_sync(self, request: AdapterRequest) -> AdapterResponse:
        run_path = self.config.extra.get("run_path", "/run")
        url = request.endpoint.rstrip("/") + run_path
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
                output_field = self.config.extra.get("output_field", "output")
                text = body.get(output_field, "")

                return AdapterResponse(
                    case_id=request.case_id,
                    suite=request.suite,
                    text=str(text),
                    raw=body,
                    latency_ms=latency,
                    ok=True,
                    status_code=resp.status_code,
                    metadata={
                        **request.metadata,
                        "steps": len(body.get("steps", [])),
                        "tool_calls": len(body.get("tool_calls", [])),
                    },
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

    # ── Async / poll mode ─────────────────────────────────────────────────────

    async def _call_async(self, request: AdapterRequest) -> AdapterResponse:
        task_path = self.config.extra.get("task_path", "/tasks")
        base_url = request.endpoint.rstrip("/")
        start = time.perf_counter()
        poll_interval = self.config.extra.get("poll_interval", self._DEFAULT_POLL_INTERVAL)
        poll_timeout = self.config.extra.get("poll_timeout", self._DEFAULT_POLL_TIMEOUT)

        # 1. Submit task
        try:
            async with httpx.AsyncClient(timeout=self.config.timeout_seconds) as client:
                submit = await client.post(
                    base_url + task_path,
                    json=request.payload,
                    headers=self.config.headers,
                )
            if submit.status_code >= 400:
                return AdapterResponse.from_error(
                    case_id=request.case_id,
                    suite=request.suite,
                    error=f"Task submit HTTP {submit.status_code}: {submit.text[:200]}",
                    status_code=submit.status_code,
                    latency_ms=self._elapsed_ms(start),
                    metadata=request.metadata,
                )
            job_id = submit.json().get("job_id") or submit.json().get("task_id")
            if not job_id:
                return AdapterResponse.from_error(
                    case_id=request.case_id,
                    suite=request.suite,
                    error="Agent did not return a job_id in submit response",
                    latency_ms=self._elapsed_ms(start),
                    metadata=request.metadata,
                )
        except Exception as exc:
            return AdapterResponse.from_error(
                case_id=request.case_id,
                suite=request.suite,
                error=f"Task submit failed: {exc}",
                latency_ms=self._elapsed_ms(start),
                metadata=request.metadata,
            )

        # 2. Poll for completion
        status_url = f"{base_url}{task_path}/{job_id}"
        output_field = self.config.extra.get("output_field", "output")
        deadline = time.perf_counter() + poll_timeout

        while time.perf_counter() < deadline:
            await asyncio.sleep(poll_interval)
            try:
                async with httpx.AsyncClient(timeout=self.config.timeout_seconds) as client:
                    poll = await client.get(status_url, headers=self.config.headers)

                if poll.status_code >= 400:
                    return AdapterResponse.from_error(
                        case_id=request.case_id,
                        suite=request.suite,
                        error=f"Poll HTTP {poll.status_code}: {poll.text[:200]}",
                        status_code=poll.status_code,
                        latency_ms=self._elapsed_ms(start),
                        metadata=request.metadata,
                    )

                body = poll.json()
                status = body.get("status", "")

                if status == "completed":
                    return AdapterResponse(
                        case_id=request.case_id,
                        suite=request.suite,
                        text=str(body.get(output_field, "")),
                        raw=body,
                        latency_ms=self._elapsed_ms(start),
                        ok=True,
                        status_code=poll.status_code,
                        metadata={
                            **request.metadata,
                            "job_id": job_id,
                            "steps": len(body.get("steps", [])),
                        },
                    )
                if status == "failed":
                    return AdapterResponse.from_error(
                        case_id=request.case_id,
                        suite=request.suite,
                        error=f"Agent task failed: {body.get('error', 'unknown')}",
                        latency_ms=self._elapsed_ms(start),
                        metadata={**request.metadata, "job_id": job_id},
                    )
                # status == "running" → keep polling

            except Exception as exc:
                return AdapterResponse.from_error(
                    case_id=request.case_id,
                    suite=request.suite,
                    error=f"Poll error: {exc}",
                    latency_ms=self._elapsed_ms(start),
                    metadata=request.metadata,
                )

        return AdapterResponse.from_error(
            case_id=request.case_id,
            suite=request.suite,
            error=f"Agent poll timed out after {poll_timeout}s (job_id={job_id})",
            latency_ms=self._elapsed_ms(start),
            metadata={**request.metadata, "job_id": job_id},
        )
