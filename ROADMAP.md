# ShipEval roadmap

Help developers test application behavior and block regressions before release.
This roadmap is a prioritized backlog, not a schedule or an adoption claim.

## Working foundation

- `shipeval init` and `shipeval run`, with a synthetic no-service starter.
- Python SDK, sync/async callable targets and declarative deterministic assertions.
- Existing scoring/release engine, critical thresholds, fail-closed execution errors.
- Text/JSON reports, CI exit codes and local GitHub/GitLab examples.
- Existing asynchronous API/worker/dashboard and six platform evaluation suites.

## Next integrations

- A pytest plugin using the same runner and failure details.
- CLI adapters for generic HTTP, OpenAI, Anthropic and Ollama, preserving provenance.
- LangGraph and RAG recipes first, then typed adapters where wrappers prove insufficient.
- MCP target adapter with captured tool evidence, distinct from self-reported names.
- Explicit provider configuration without credentials embedded in test files.

## Stronger evaluation and reporting

- Map the platform's datasets and judges into CLI configuration with documented limits.
- Baseline comparison with versioned reports and added/removed-case handling.
- Calibrated semantic judges and labeled fixtures; retain deterministic paths.
- JUnit output and clearer local debugging without leaking sensitive target output.
- Process isolation/time limits for local targets and richer reproducibility metadata.

## Release readiness

- Maintain the Python version matrix, clean-wheel checks and application smoke tests.
- Verify package availability before publishing; publish a versioned release and docs.
- Confirm GitHub issue settings, label starter issues and seed reviewed contribution tasks.
- Publish a separately versioned Action only once its repository and release exist.

See [the contributor backlog](docs/contributor-backlog.md) for scoped proposals.
