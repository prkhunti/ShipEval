"""
Base types and abstract interface for all target adapters.

Every adapter turns a Case into an AdapterRequest, calls the system under
test, and returns an AdapterResponse. The eval runner only ever sees these
two types — it never knows which adapter is behind them.
"""

from __future__ import annotations

import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from packages.datasets.models import Case

# ── Standardised I/O types ────────────────────────────────────────────────────


@dataclass
class AdapterRequest:
    """
    Normalised input sent to the system under test.
    Adapters build this from a raw Case before making the HTTP call.
    """

    case_id: uuid.UUID
    suite: str
    # The payload forwarded to the target endpoint (adapter-specific structure)
    payload: dict[str, Any]
    # Resolved endpoint URL (system endpoint or version override)
    endpoint: str
    # Arbitrary key-value pairs the adapter wants to carry forward (headers, model name, etc.)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class AdapterResponse:
    """
    Normalised output from the system under test.
    Judges receive this — they never touch the raw HTTP response.
    """

    case_id: uuid.UUID
    suite: str
    # The primary text output from the system
    text: str
    # Raw JSON body returned by the endpoint (for schema judges)
    raw: dict[str, Any] = field(default_factory=dict)
    # Wall-clock latency in milliseconds
    latency_ms: float = 0.0
    # True if the call succeeded; False means the system returned an error
    ok: bool = True
    # HTTP status code or None for non-HTTP failures
    status_code: int | None = None
    # Error message when ok=False
    error: str | None = None
    # Pass-through metadata from the request
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def failed(self) -> bool:
        return not self.ok

    @classmethod
    def from_error(
        cls,
        case_id: uuid.UUID,
        suite: str,
        error: str,
        status_code: int | None = None,
        latency_ms: float = 0.0,
        metadata: dict[str, Any] | None = None,
    ) -> AdapterResponse:
        return cls(
            case_id=case_id,
            suite=suite,
            text="",
            ok=False,
            status_code=status_code,
            error=error,
            latency_ms=latency_ms,
            metadata=metadata or {},
        )


# ── Adapter config ─────────────────────────────────────────────────────────────


@dataclass
class AdapterConfig:
    """
    Runtime configuration injected into every adapter.
    Sourced from the registered system + system version records.
    """

    system_id: uuid.UUID
    system_name: str
    system_type: str
    endpoint: str
    # Provider is set only for direct hosted/local model systems.
    provider: str | None = None
    # Per-version override (takes priority over endpoint)
    endpoint_override: str | None = None
    model_name: str | None = None
    prompt_version: str | None = None
    # Extra headers to include in every request (e.g. Authorization)
    headers: dict[str, str] = field(default_factory=dict)
    # Request timeout in seconds
    timeout_seconds: float = 30.0
    # Retry config
    max_retries: int = 3
    retry_backoff_seconds: float = 1.0
    # Adapter-specific extras (e.g. top_k for RAG, max_tokens for chat)
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def resolved_endpoint(self) -> str:
        return self.endpoint_override or self.endpoint


# ── Abstract base class ────────────────────────────────────────────────────────


class BaseAdapter(ABC):
    """
    Abstract target adapter. One concrete subclass per system type.

    Lifecycle per case:
        1. build_request(case)  → AdapterRequest
        2. call(request)        → AdapterResponse   (makes the HTTP call)
        3. run(case)            = build_request + call  (convenience)
    """

    def __init__(self, config: AdapterConfig) -> None:
        self.config = config

    # ── Subclass contract ──────────────────────────────────────────────────────

    @abstractmethod
    def build_request(self, case: Case) -> AdapterRequest:
        """
        Translate a domain Case into an AdapterRequest.
        No I/O here — pure transformation.
        """

    @abstractmethod
    async def call(self, request: AdapterRequest) -> AdapterResponse:
        """
        Execute the request against the target system.
        Must handle timeouts, retries, and error normalisation internally.
        Returns AdapterResponse — never raises.
        """

    # ── Shared helpers ─────────────────────────────────────────────────────────

    async def run(self, case: Case) -> AdapterResponse:
        """Build the request and call the system. Main entry point for the runner."""
        request = self.build_request(case)
        return await self.call(request)

    async def aclose(self) -> None:
        """Release adapter-owned resources."""

    def _base_metadata(self) -> dict[str, Any]:
        return {
            "system_id": str(self.config.system_id),
            "system_name": self.config.system_name,
            "system_type": self.config.system_type,
            "provider": self.config.provider,
            "model_name": self.config.model_name,
            "prompt_version": self.config.prompt_version,
        }

    @staticmethod
    def _elapsed_ms(start: float) -> float:
        return round((time.perf_counter() - start) * 1000, 2)
