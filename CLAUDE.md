# CLAUDE.md

This file provides guidance to Claude Code when working with code in this repository.

## Project

ShipEval tests AI application behavior and gates releases, with a standalone
Python SDK/CLI and an optional persisted evaluation platform.

## Stack

- **API**: FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, Python 3.12
- **Worker**: Celery + Redis
- **Database**: PostgreSQL 16 (host port 5433 to avoid conflict with local Postgres)
- **Dashboard**: Next.js 14, TypeScript, Tailwind CSS
- **LLMs**: OpenAI, Anthropic, Ollama, one trusted OpenAI-compatible endpoint,
  and a deterministic mock through `packages/llm/`

## Common commands

```bash
make dev          # start dev stack (bind mounts + hot reload)
make up           # start prod-like stack
make test         # run all tests inside Docker
make test-unit    # host Python with the dev extra, no DB required
make lint         # ruff check
make typecheck    # mypy
make format       # ruff format
make demo         # offline demo — no API keys or services needed
make smoke        # complete mock API/worker/database smoke
make qwen-smoke   # complete real local-model smoke
```

## Layout

```
apps/api/       FastAPI service
apps/worker/    Celery worker
apps/dashboard/ Next.js dashboard
packages/       shared libraries (LLMs, adapters, judges, suites, gating, scoring)
infra/          Docker Compose files
alembic/        database migrations
data/           sample datasets (JSONL)
scripts/        dev/prod startup scripts
tests/          unit/, integration/, eval/
```

## Key conventions

- `pyproject.toml` is the single source of truth for deps and tool config.
- No `requirements.txt`. Install extras: `pip install -e ".[api,worker,platform,dev]"`.
- `T | None` union syntax throughout — never `Optional[T]`.
- `packages/` public classes/functions use NumPy-format docstrings.
- Structured logging with dot-notation event names and `extra={}`.
- Compose files live in `infra/` — base `docker-compose.yaml` (prod) and overlay `docker-compose.dev.yaml` (dev).
- Provider/model choices must be resolved by the server-owned allowlist. Never
  accept API keys or arbitrary provider URLs from request payloads.

Standalone SDK development supports a host virtual environment with `.[sdk-dev]`.
Keep platform services Docker-first. Welcome public contributions with tested examples.
