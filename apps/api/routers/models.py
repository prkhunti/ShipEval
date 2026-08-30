"""Read-only API for the server-owned model catalog."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from apps.api.config import settings
from packages.llm.catalog import ModelCatalog, ModelSpec, parse_model_specs
from packages.llm.exceptions import LLMConfigurationError
from packages.schemas.llm import ModelAvailabilityResponse, ModelCatalogResponse

router = APIRouter(prefix="/models", tags=["Models"])


def _catalog() -> ModelCatalog:
    return ModelCatalog(
        parse_model_specs(settings.llm_allowed_models),
        ModelSpec(settings.llm_provider, settings.llm_model),
    )


def _configured(provider: str) -> tuple[bool, str | None]:
    if provider == "openai":
        configured = bool(settings.openai_api_key)
        return configured, None if configured else "OPENAI_API_KEY is not configured"
    if provider == "anthropic":
        configured = bool(settings.anthropic_api_key)
        return configured, None if configured else "ANTHROPIC_API_KEY is not configured"
    if provider == "openai_compatible":
        configured = bool(settings.openai_compatible_base_url)
        reason = None if configured else "Compatible endpoint is not configured"
        return configured, reason
    if provider in {"ollama", "mock"}:
        return True, None
    return False, "Unsupported provider"


@router.get("", response_model=ModelCatalogResponse)
def list_models() -> ModelCatalogResponse:
    """Return allowlisted models and configuration availability."""
    try:
        catalog = _catalog()
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    items: list[ModelAvailabilityResponse] = []
    for model in catalog.models:
        configured, reason = _configured(model.provider)
        items.append(
            ModelAvailabilityResponse(
                id=model.id,
                provider=model.provider,
                model=model.model,
                local=model.local,
                configured=configured,
                reason=reason,
            )
        )
    return ModelCatalogResponse(default=catalog.default.id, items=items)
