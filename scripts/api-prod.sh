#!/bin/sh
set -eu

. "$(dirname "$0")/_docker_guard.sh"

exec uvicorn apps.api.main:app --host 0.0.0.0 --port "${PORT:-8000}"
