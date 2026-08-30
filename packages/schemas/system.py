import uuid
from datetime import datetime
from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

SystemType = Literal["text", "model", "rag", "agent", "tool_calling", "custom"]
ProviderType = Literal["openai", "anthropic", "ollama", "openai_compatible", "mock"]


# ── System ────────────────────────────────────────────────────────────────────


class SystemCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    type: SystemType
    provider: ProviderType | None = Field(
        None,
        description="Server-configured provider for a direct model system",
    )
    endpoint: str | None = Field(None, description="Base URL of the system under test")
    owner: str | None = None
    description: str | None = None
    tags: dict[str, str] = Field(default_factory=dict)


class SystemUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    type: SystemType | None = None
    provider: ProviderType | None = None
    endpoint: str | None = None
    owner: str | None = None
    description: str | None = None
    tags: dict[str, str] | None = None


class SystemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    type: str
    provider: str | None
    endpoint: str | None
    owner: str | None
    description: str | None
    tags: dict | None
    created_at: datetime
    updated_at: datetime


class SystemListResponse(BaseModel):
    total: int
    items: list[SystemResponse]


# ── SystemVersion ─────────────────────────────────────────────────────────────


class SystemVersionCreate(BaseModel):
    model_name: str | None = Field(None, max_length=255)
    prompt_version: str | None = Field(None, max_length=128)
    release_tag: str | None = Field(None, max_length=128)
    endpoint_override: str | None = Field(
        None, description="Override the system endpoint for this version"
    )
    metadata: dict = Field(default_factory=dict)


class SystemVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    system_id: uuid.UUID
    model_name: str | None
    prompt_version: str | None
    release_tag: str | None
    endpoint_override: str | None
    metadata: dict | None = Field(
        validation_alias=AliasChoices("metadata", "version_metadata"),
        serialization_alias="metadata",
    )
    created_at: datetime


class SystemVersionListResponse(BaseModel):
    total: int
    items: list[SystemVersionResponse]
