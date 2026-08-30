#!/bin/sh
set -eu

. "$(dirname "$0")/_docker_guard.sh"

exec celery -A apps.worker.main worker --loglevel=debug
