"""API schemas for the allowlisted model catalog."""

from __future__ import annotations

from pydantic import BaseModel


class ModelAvailabilityResponse(BaseModel):
    """One model exposed by the server-owned catalog."""

    id: str
    provider: str
    model: str
    local: bool
    configured: bool
    reason: str | None = None


class ModelCatalogResponse(BaseModel):
    """Allowlisted models and the deployment default."""

    default: str
    items: list[ModelAvailabilityResponse]
