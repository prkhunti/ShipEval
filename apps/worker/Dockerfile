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

# ── dev: full tooling for local development (not shipped to production) ────────
FROM base AS dev

RUN pip install --no-cache-dir ".[worker,platform,dev]"

COPY packages/   ./packages/
COPY apps/       ./apps/
COPY scripts/    ./scripts/
COPY data/       ./data/
COPY tests/      ./tests/

RUN chmod +x ./scripts/worker-prod.sh ./scripts/worker-dev.sh

CMD ["sh", "./scripts/worker-dev.sh"]

# ── prod: minimal production image ────────────────────────────────────────────
FROM base AS prod

RUN pip install --no-cache-dir ".[worker,platform]"

COPY packages/    ./packages/
COPY apps/api/    ./apps/api/
COPY apps/worker/ ./apps/worker/
COPY scripts/     ./scripts/

RUN chmod +x ./scripts/worker-prod.sh ./scripts/worker-dev.sh

CMD ["./scripts/worker-prod.sh"]
