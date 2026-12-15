from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

from packages.database import DatabaseURL


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Redis broker — default matches Docker service name
    redis_url: str = "redis://redis:6379/0"

    # Database — default matches Docker service name
    database_url: DatabaseURL = "postgresql+psycopg2://shipeval:shipeval@db:5432/shipeval"

    # -- Model providers -------------------------------------------------------
    llm_provider: str = "mock"
    llm_model: str = "mock"
    llm_allowed_models: str = (
        "mock::mock,ollama::qwen2.5:1.5b-instruct,openai::gpt-4.1-mini,anthropic::claude-sonnet-5"
    )
    llm_request_timeout_s: float = 120.0
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    ollama_base_url: str = "http://ollama:11434"
    openai_compatible_base_url: str = ""
    openai_compatible_api_key: str = ""

    # Celery
    celery_task_serializer: str = "json"
    celery_result_serializer: str = "json"
    celery_accept_content: list[str] = ["json"]
    celery_timezone: str = "UTC"


@lru_cache
def get_settings() -> WorkerSettings:
    """Return the cached worker configuration."""
    return WorkerSettings()


settings = get_settings()
