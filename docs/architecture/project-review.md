# Project Structure And Improvement Review

This review records the highest-impact gaps found in the original repository,
the changes made to close them, and the remaining roadmap. It is intentionally
separate from the README so architectural judgment stays visible without
turning the project page into an audit log.

## Findings And Resolutions

| Priority | Original finding | Resolution |
| --- | --- | --- |
| Critical | The Celery run task was a no-op, so the persisted pipeline could not execute | Implemented loading, state transitions, target calls, judging, aggregation, gating, persistence, retry cleanup, and failure recording |
| Critical | LLM judging was hardwired to Anthropic and target model calls assumed one HTTP shape | Added a provider-neutral client contract, allowlisted catalog, and factories for OpenAI, Anthropic, Ollama, compatible APIs, and mock |
| Critical | There was no complete system test | Added Dockerized mock and local-Qwen smoke paths plus a database-backed worker integration test |
| High | Bias and refusal suites were incomplete | Implemented suite orchestration and a structured provider-neutral bias judge |
| High | Target output and model provenance were not first-class persisted data | Added output, target provider/model, judge provider/model, token, latency, task, and failure fields |
| High | Model selection could not be discovered safely | Added `GET /models` with server-controlled availability and no credential exposure |
| High | Tests could run against an unmigrated reused database volume | Made every database-backed test target apply Alembic migrations first |
| Medium | CI and architecture documents were empty | Added Compose validation, lint, type, tests, dashboard build, architecture notes, and ADRs |
| Medium | The development Compose file duplicated base configuration | Converted it to a true overlay used together with the base file |

## Resulting Structure

The dependency direction is now:

```text
API / Worker
    -> model catalog and provider factory
    -> adapters
    -> suites
    -> judges
    -> scoring and gates
    -> persistence
```

Provider SDKs terminate at `packages/llm/`. Suites do not know whether a target
or judge is OpenAI, Anthropic, Ollama, compatible, or mock.

## Recommended Next Improvements

### Before Any Production Claim

1. Add authentication, authorization, tenant isolation, and audit identities.
2. Move credentials to a managed secret store and apply outbound network policy.
3. Add worker time limits, dead-letter handling, cancellation, and explicit
   provider quota/rate-limit controls.
4. Define retention, redaction, and encryption policies for prompts, outputs,
   datasets, and judge rationales.
5. Add OpenTelemetry traces and metrics for queue delay, provider latency,
   retries, errors, token usage, and estimated cost.

### Evaluation Rigor

1. Build a human-labeled calibration set for every semantic rubric.
2. Measure judge agreement, sensitivity, specificity, and variance across
   repeated runs and judge models.
3. Version rubrics, thresholds, datasets, and judge configurations in the
   persisted run contract.
4. Add semantic regression metrics and adversarially generated cases while
   retaining deterministic controls.
5. Expand the small sample datasets before interpreting scores as evidence.

### Product And Developer Experience

1. Add dashboard workflows for model availability, run creation, cancellation,
   retry, and side-by-side version comparison.
2. Add pagination cursors and database indexes based on measured query plans.
3. Publish a short dashboard capture generated from a known smoke run.
4. Add deployment manifests only when there is a concrete target environment
   and threat model.

These are deliberate scope boundaries, not hidden claims. The current project
demonstrates provider-neutral evaluation architecture and a verified local
pipeline; it does not claim production hardening or benchmark validity.
