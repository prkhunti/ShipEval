#!/bin/sh
set -eu

. "$(dirname "$0")/_docker_guard.sh"

set +e
python - <<'PY'
from sqlalchemy import create_engine, inspect

from apps.api.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
inspector = inspect(engine)
tables = set(inspector.get_table_names())
core_tables = {
    "systems",
    "system_versions",
    "datasets",
    "dataset_cases",
    "eval_runs",
    "eval_case_results",
}

has_alembic = "alembic_version" in tables
has_legacy_schema = core_tables.issubset(tables)

if has_alembic:
    raise SystemExit(10)
if has_legacy_schema:
    raise SystemExit(20)
raise SystemExit(30)
PY
status=$?
set -e

if [ "$status" -eq 10 ]; then
  exec alembic upgrade head
fi

if [ "$status" -eq 20 ]; then
  echo "Legacy schema detected without alembic history; stamping current head."
  exec alembic stamp head
fi

exec alembic upgrade head
