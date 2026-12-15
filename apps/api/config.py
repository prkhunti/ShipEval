from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

from packages.database import DatabaseURL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database — default matches Docker service name; override in .env for local dev
    database_url: DatabaseURL = "postgresql+psycopg2://shipeval:shipeval@db:5432/shipeval"

    # Redis — default matches Docker service name; override in .env for local dev
    redis_url: str = "redis://redis:6379/0"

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

    # -- Run dispatch ----------------------------------------------------------
    eval_run_dispatch_enabled: bool = False

    # App
    app_title: str = "ShipEval API"
    app_version: str = "0.1.0"
    debug: bool = False


@lru_cache
def get_settings() -> Settings:
    """Return the cached API configuration."""
    return Settings()


settings = get_settings()
