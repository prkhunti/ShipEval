# Contributing to ShipEval

Issues and pull requests are welcome. Contribute assertions, target adapters,
examples, documentation or evaluation fixtures. Start with the
[roadmap](ROADMAP.md) and [starter tasks](docs/contributor-backlog.md).

## Standalone SDK and CLI

Use Python 3.12+ in a virtual environment:

```bash
python -m pip install -e ".[sdk-dev]"
python -m pytest tests/unit/test_shipeval_sdk.py
python -m ruff check packages/shipeval tests/unit/test_shipeval_sdk.py
python -m mypy --follow-imports=silent packages/shipeval
shipeval init /tmp/my-shipeval-example
shipeval run /tmp/my-shipeval-example/shipeval.yaml
```

SDK checks need no Docker or provider credentials. Use synthetic fixtures and
include failure cases. Keep runtime imports independent of application services.

## Offline unit tests

Install `python -m pip install -e ".[dev]"` in an activated environment, then run
`make test-unit`. The full unit suite includes mocked HTTP adapters. Router tests
use the isolated PostgreSQL test service and live under `tests/integration/routers`.

## Application development

Use the Docker development overlay and existing `make test`, `make lint` and
`make typecheck` commands. The API and worker installation now includes the
`platform` extra for database/settings dependencies. The Dockerfiles select it.
Changes to run lifecycle or provider behavior also need the appropriate smoke test.

## Propose and submit a change

1. Describe the user problem and expected behavior; discuss new contracts first.
2. Make a focused branch with tests, examples and any needed documentation.
3. Explain the behavior, checks actually run and limitations in your pull request.
4. Update CHANGELOG.md for user-facing changes and respond to review feedback.

Follow AGENTS.md and pyproject.toml. Public package APIs use NumPy-format docstrings.
Never describe a lexical assertion or reported tool name as a semantic/safety proof.
Do not include secrets, private evaluation data or content you cannot redistribute.
Contributions use the MIT license. No response-time or merge guarantee is implied.
See [SECURITY.md](SECURITY.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
