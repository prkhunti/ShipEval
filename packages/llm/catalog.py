"""Allowlisted model catalog for safe provider and model selection."""

from __future__ import annotations

from dataclasses import dataclass

from packages.llm.exceptions import LLMConfigurationError

SUPPORTED_PROVIDERS = frozenset({"openai", "anthropic", "ollama", "openai_compatible", "mock"})


@dataclass(frozen=True)
class ModelSpec:
    """A provider and model pair exposed by the deployment.

    Parameters
    ----------
    provider
        Stable provider identifier.
    model
        Provider-specific model identifier.
    """

    provider: str
    model: str

    @property
    def id(self) -> str:
        """Return the canonical ``provider::model`` identifier."""
        return f"{self.provider}::{self.model}"

    @property
    def local(self) -> bool:
        """Return whether the selection can run without a paid hosted API."""
        return self.provider in {"ollama", "mock"}


def parse_model_specs(value: str) -> tuple[ModelSpec, ...]:
    """Parse a comma-separated model allowlist.

    Parameters
    ----------
    value
        Comma-separated ``provider::model`` entries.

    Returns
    -------
    tuple[ModelSpec, ...]
        Deduplicated entries in declaration order.

    Raises
    ------
    LLMConfigurationError
        If the allowlist is empty or contains an invalid entry.
    """
    specs: list[ModelSpec] = []
    seen: set[str] = set()
    for raw_entry in value.split(","):
        entry = raw_entry.strip()
        if not entry:
            continue
        provider, separator, model = entry.partition("::")
        provider = provider.strip().lower()
        model = model.strip()
        if not separator or not provider or not model:
            raise LLMConfigurationError(f"Invalid model entry {entry!r}; expected provider::model")
        if provider not in SUPPORTED_PROVIDERS:
            supported = ", ".join(sorted(SUPPORTED_PROVIDERS))
            raise LLMConfigurationError(
                f"Unsupported provider {provider!r}; choose one of: {supported}"
            )
        spec = ModelSpec(provider=provider, model=model)
        if spec.id not in seen:
            specs.append(spec)
            seen.add(spec.id)

    if not specs:
        raise LLMConfigurationError("LLM_ALLOWED_MODELS must contain at least one model")
    return tuple(specs)


class ModelCatalog:
    """Resolve model choices against a server-controlled allowlist.

    Parameters
    ----------
    models
        Provider/model pairs enabled by the deployment.
    default
        Default pair used when a selection is omitted.
    """

    def __init__(self, models: tuple[ModelSpec, ...], default: ModelSpec) -> None:
        self._models = models
        self._by_id = {model.id: model for model in models}
        if default.id not in self._by_id:
            raise LLMConfigurationError(
                f"Default model {default.id!r} is not present in LLM_ALLOWED_MODELS"
            )
        self._default = self._by_id[default.id]

    @property
    def models(self) -> tuple[ModelSpec, ...]:
        """Return all allowlisted models in display order."""
        return self._models

    @property
    def default(self) -> ModelSpec:
        """Return the configured default model."""
        return self._default

    def resolve(self, provider: str | None, model: str | None) -> ModelSpec:
        """Resolve an optional provider and model selection.

        Parameters
        ----------
        provider
            Requested provider, or ``None`` to use the default.
        model
            Requested model, or ``None`` to use the default.

        Returns
        -------
        ModelSpec
            Allowlisted selection.

        Raises
        ------
        LLMConfigurationError
            If the selection is partial or not allowlisted.
        """
        if provider is None and model is None:
            return self._default
        if not provider or not model:
            raise LLMConfigurationError("Provider and model must be selected together")
        model_id = f"{provider.lower()}::{model}"
        try:
            return self._by_id[model_id]
        except KeyError as exc:
            raise LLMConfigurationError(
                f"Model {model_id!r} is not enabled by this deployment"
            ) from exc
