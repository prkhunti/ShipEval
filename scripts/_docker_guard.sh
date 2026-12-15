#!/bin/sh
# Refuse to run outside the project's Docker images.
# Sourced by every entrypoint script in scripts/.

if [ "${SHIPEVAL_IN_DOCKER:-}" != "1" ] && [ ! -f /.dockerenv ]; then
    script_name=$(basename "${0:-this script}")
    cat >&2 <<EOF
error: $script_name must be run inside the ShipEval Docker stack.

The application stack runs in Docker. The standalone shipeval CLI also runs on the host.
Use one of:
  make dev        # development stack with hot reload
  make up         # production-style stack
  make test       # tests inside the test container

See README.md for the full list of make targets.
EOF
    exit 1
fi
