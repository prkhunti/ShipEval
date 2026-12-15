# ── base: shared system dependencies ─────────────────────────────────────────
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    SHIPEVAL_IN_DOCKER=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
        curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml LICENSE ./
COPY packages/ ./packages/
RUN pip install --no-cache-dir --upgrade pip

# ── dev: test + lint tooling (not shipped to production) ─────────────────────
FROM base AS dev

# Install all extras so tests can exercise every code path
RUN pip install --no-cache-dir ".[api,worker,platform,dev]"

COPY packages/ ./packages/
COPY apps/     ./apps/
COPY alembic/  ./alembic/
COPY alembic.ini ./
COPY scripts/  ./scripts/
COPY data/     ./data/
COPY tests/    ./tests/

RUN chmod +x ./scripts/api-prod.sh ./scripts/api-dev.sh ./scripts/migrate.sh

CMD ["pytest", "tests/", "-v", "--tb=short"]

# ── prod: minimal production image ────────────────────────────────────────────
FROM base AS prod

RUN pip install --no-cache-dir ".[api,platform]"

COPY packages/ ./packages/
COPY apps/api/ ./apps/api/
COPY alembic/  ./alembic/
COPY alembic.ini ./
COPY scripts/  ./scripts/

EXPOSE 8000

RUN chmod +x ./scripts/api-prod.sh ./scripts/api-dev.sh ./scripts/migrate.sh

CMD ["./scripts/api-prod.sh"]
