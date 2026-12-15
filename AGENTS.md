# AGENTS.md

Repository-specific guidance for ShipEval. The portfolio-wide conventions in
the parent `AGENTS.md` also apply.

## Project

ShipEval is an AI assurance, red-teaming, regression, and release-gating
platform. It evaluates registered systems asynchronously and persists case
outputs, provider provenance, judge evidence, aggregate metrics, and gate
decisions.

## Architecture

- `apps/api/`: FastAPI routes, SQLAlchemy models, settings, and Celery dispatch
- `apps/worker/`: the complete persisted evaluation-run orchestrator
- `apps/dashboard/`: Next.js run and failure explorer
- `packages/llm/`: allowlisted provider catalog, client contract, and factories
- `packages/adapters/`: system-under-test boundaries
- `packages/suites/`: suite orchestration
- `packages/judges/`: deterministic, LLM, reference, and hybrid judges
- `packages/scoring/` and `packages/gating/`: metrics and release decisions
- `tests/unit/`, `tests/integration/`, `tests/eval/`: contract and system checks

Provider credentials and base URLs are server-owned. API payloads may select only
an allowlisted `provider::model` pair.

## Common Commands

```bash
make help           # list all Docker-first commands
make demo           # deterministic no-service demonstration
make smoke          # complete mock API/queue/worker/database pipeline
make qwen-smoke     # complete pipeline using local Qwen through Ollama
make test           # all pytest groups
make lint           # Ruff
make typecheck      # mypy
make check          # lint, typecheck, tests
```

The application is Docker-first. Use the Compose development overlay for API/worker
work. The standalone SDK and CLI support Python 3.12+ on the host without services;
install `.[sdk-dev]` for its tests. Keep application dependencies in the platform extra.

## Implementation Rules

- Keep provider SDK details inside `packages/llm/clients.py`.
- Resolve provider/model choices through `ModelCatalog` before constructing a
  client.
- Never accept provider credentials or arbitrary base URLs in request schemas.
- Preserve target and judge provider/model provenance in stored case results.
- Keep rule-based and mock paths deterministic and network-free.
- Add a migration for every ORM schema change.
- Update the end-to-end smoke when changing the run lifecycle.

## Public toolkit

- Welcome contributions with examples and tests; preserve existing rename changes.
- Keep the standalone runner free of application/ORM/provider imports.
- A passing gate means configured checks passed, not a guarantee of AI safety.
- Execution errors must block CLI gates even with permissive thresholds.
