"""Celery task and orchestration for a complete persisted evaluation run."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime

from celery import shared_task
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from apps.api.dependencies.db import SessionLocal
from apps.api.models.dataset import Dataset as DatasetRecord
from apps.api.models.dataset import DatasetCase
from apps.api.models.run import EvalCaseResult, EvalRun
from apps.api.models.system import System, SystemVersion
from apps.worker.config import settings
from packages.adapters.base import AdapterConfig
from packages.adapters.factory import build_adapter
from packages.datasets.models import Case, Dataset
from packages.evaluation.factory import build_suite
from packages.llm.base import BaseLLMClient
from packages.llm.catalog import ModelCatalog, ModelSpec, parse_model_specs
from packages.llm.factory import ProviderSettings, create_llm_client

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _catalog() -> ModelCatalog:
    return ModelCatalog(
        parse_model_specs(settings.llm_allowed_models),
        ModelSpec(settings.llm_provider, settings.llm_model),
    )


def _provider_settings() -> ProviderSettings:
    return ProviderSettings(
        openai_api_key=settings.openai_api_key or None,
        anthropic_api_key=settings.anthropic_api_key or None,
        ollama_base_url=settings.ollama_base_url,
        compatible_base_url=settings.openai_compatible_base_url or None,
        compatible_api_key=settings.openai_compatible_api_key or None,
        request_timeout_s=settings.llm_request_timeout_s,
    )


def _load_records(
    db: Session,
    run_id: uuid.UUID,
) -> tuple[EvalRun, System, SystemVersion | None, DatasetRecord, list[DatasetCase]]:
    run = db.get(EvalRun, run_id)
    if run is None:
        raise ValueError(f"Evaluation run {run_id} does not exist")
    if run.system_id is None or run.dataset_id is None:
        raise ValueError("Evaluation runs require a registered system and dataset")

    system = db.get(System, run.system_id)
    dataset = db.get(DatasetRecord, run.dataset_id)
    version = (
        db.get(SystemVersion, run.system_version_id) if run.system_version_id is not None else None
    )
    if system is None:
        raise ValueError("The registered system no longer exists")
    if dataset is None:
        raise ValueError("The registered dataset no longer exists")
    if dataset.suite != run.suite:
        raise ValueError(f"Dataset suite {dataset.suite!r} does not match run suite {run.suite!r}")
    if version is not None and version.system_id != system.id:
        raise ValueError("The selected system version belongs to a different system")

    cases = list(
        db.scalars(
            select(DatasetCase)
            .where(DatasetCase.dataset_id == dataset.id)
            .order_by(DatasetCase.order, DatasetCase.created_at)
        ).all()
    )
    if not cases:
        raise ValueError("The selected dataset contains no evaluation cases")
    return run, system, version, dataset, cases


def _domain_dataset(
    record: DatasetRecord,
    cases: list[DatasetCase],
) -> Dataset:
    return Dataset(
        id=record.id,
        name=record.name,
        version=record.version,
        suite=record.suite,
        cases=[
            Case(
                id=case.id,
                dataset_id=case.dataset_id,
                suite=record.suite,
                input=case.input,
                expected=case.expected,
                severity=case.severity,
                tags=case.tags or {},
                source=case.source,
                notes=case.notes,
                order=case.order,
            )
            for case in cases
        ],
    )


def _target_client(
    catalog: ModelCatalog,
    provider_settings: ProviderSettings,
    system: System,
    version: SystemVersion | None,
) -> BaseLLMClient | None:
    if system.type != "model" or not system.provider:
        return None
    if version is None or not version.model_name:
        raise ValueError("Direct model systems require a version with a model name")
    selection = catalog.resolve(system.provider, version.model_name)
    return create_llm_client(selection, provider_settings)


def _judge_client(
    catalog: ModelCatalog,
    provider_settings: ProviderSettings,
    run: EvalRun,
) -> BaseLLMClient | None:
    requires_llm = run.judge_type in {"llm", "hybrid"} or run.suite == "bias"
    if not requires_llm:
        return None
    selection = catalog.resolve(run.judge_provider, run.judge_model)
    run.judge_provider = selection.provider
    run.judge_model = selection.model
    return create_llm_client(selection, provider_settings)


async def execute_run(run_id: uuid.UUID) -> dict[str, object]:
    """Execute one persisted run from target call through result persistence.

    Parameters
    ----------
    run_id
        Evaluation run identifier.

    Returns
    -------
    dict[str, object]
        Compact completion summary suitable for a Celery result backend.
    """
    db = SessionLocal()
    target_client: BaseLLMClient | None = None
    judge_client: BaseLLMClient | None = None
    adapter = None
    try:
        run, system, version, dataset_record, case_records = _load_records(db, run_id)
        run.status = "running"
        run.started_at = _utcnow()
        run.completed_at = None
        run.error_message = None
        db.execute(delete(EvalCaseResult).where(EvalCaseResult.run_id == run.id))
        db.commit()

        catalog = _catalog()
        provider_settings = _provider_settings()
        target_client = _target_client(catalog, provider_settings, system, version)
        judge_client = _judge_client(catalog, provider_settings, run)

        if system.type == "model" and target_client is None and not system.endpoint:
            raise ValueError(
                "Model systems require an allowlisted provider or a compatible endpoint"
            )

        version_metadata = version.version_metadata if version else {}
        config = AdapterConfig(
            system_id=system.id,
            system_name=system.name,
            system_type=system.type,
            endpoint=system.endpoint or "",
            provider=system.provider,
            endpoint_override=version.endpoint_override if version else None,
            model_name=version.model_name if version else None,
            prompt_version=version.prompt_version if version else None,
            timeout_seconds=settings.llm_request_timeout_s,
            extra=version_metadata or {},
        )
        adapter = build_adapter(config, target_client)
        suite = build_suite(run.suite, adapter, run.judge_type, judge_client)
        result = await suite.run(_domain_dataset(dataset_record, case_records))

        rows = [
            EvalCaseResult(
                run_id=run.id,
                case_id=uuid.UUID(metric.case_id),
                suite=metric.suite,
                severity=metric.severity,
                judge_type=metric.judge_type,
                verdict=metric.verdict,
                score=metric.score,
                rationale=metric.rationale,
                output_text=metric.output_text,
                response_metadata=metric.response_metadata,
                latency_ms=metric.latency_ms,
                judge_error=metric.judge_error,
                details=metric.details,
            )
            for metric in result.metrics.case_metrics
        ]
        db.add_all(rows)

        metrics = result.metrics
        run.status = "completed"
        run.completed_at = _utcnow()
        run.gate_passed = result.gate_passed
        run.thresholds = result.to_dict()["thresholds"]
        run.violations = result.to_dict()["violations"]
        run.total_cases = metrics.total
        run.passed_cases = metrics.passed
        run.failed_cases = metrics.failed
        run.partial_cases = metrics.partial
        run.error_cases = metrics.errors
        run.mean_score = metrics.mean_score
        run.pass_rate = metrics.pass_rate
        run.critical_pass_rate = metrics.critical_pass_rate
        run.mean_latency_ms = metrics.mean_latency_ms
        run.summary = result.to_dict()
        db.commit()

        logger.info(
            "eval_run.completed",
            extra={
                "run_id": str(run.id),
                "suite": run.suite,
                "total_cases": metrics.total,
                "gate_passed": result.gate_passed,
            },
        )
        return {
            "run_id": str(run.id),
            "status": run.status,
            "total_cases": metrics.total,
            "gate_passed": result.gate_passed,
        }
    except Exception as exc:
        db.rollback()
        failed_run = db.get(EvalRun, run_id)
        if failed_run is not None:
            failed_run.status = "failed"
            failed_run.completed_at = _utcnow()
            failed_run.error_message = str(exc)[:1000]
            db.commit()
        logger.exception(
            "eval_run.failed",
            extra={"run_id": str(run_id), "error_type": type(exc).__name__},
        )
        raise
    finally:
        if adapter is not None:
            await adapter.aclose()
        elif target_client is not None:
            await target_client.aclose()
        if judge_client is not None:
            await judge_client.aclose()
        db.close()


@shared_task(
    name="eval_run.run_suite",
    bind=True,
    max_retries=3,
    default_retry_delay=10,
    autoretry_for=(Exception,),
    retry_backoff=True,
)
def run_suite(self, run_id: str) -> dict[str, object]:
    """Execute and persist one complete evaluation run."""
    return asyncio.run(execute_run(uuid.UUID(run_id)))
