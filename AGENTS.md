# AGENTS.md

Repository-specific guidance for SentinelEval. The portfolio-wide conventions in
the parent `AGENTS.md` also apply.

## Project

SentinelEval is an AI assurance, red-teaming, regression, and release-gating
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

The repository is Docker-first. Use the base Compose file plus the development
overlay; do not run application dependencies directly on the host.

## Implementation Rules

- Keep provider SDK details inside `packages/llm/clients.py`.
- Resolve provider/model choices through `ModelCatalog` before constructing a
  client.
- Never accept provider credentials or arbitrary base URLs in request schemas.
- Preserve target and judge provider/model provenance in stored case results.
- Keep rule-based and mock paths deterministic and network-free.
- Add a migration for every ORM schema change.
- Update the end-to-end smoke when changing the run lifecycle.
