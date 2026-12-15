# Standalone CLI and Python SDK

Run `shipeval demo` for an approved synthetic release. Use `shipeval demo --regression`
to omit a required order lookup and observe exit status 1. Both commands accept
`--format json` and run without a config file or live provider.

`shipeval init [directory]` writes two synthetic starter files without overwriting
existing files. `shipeval run [config] [--format text|json]` evaluates the plan.
Paths to Python targets resolve relative to the configuration file, not the shell.
Run the CLI from a reviewed local install as described in the README.

## Target contract

Use `target: path/to/target.py:function`. The function receives each input string,
in order, and returns text, `TargetOutput`, or a dictionary with these fields:

| Field | Meaning |
| --- | --- |
| text | String used by equality/substring checks; defaults to empty. |
| tools | List of reported tool names; defaults to empty. |
| data | JSON-compatible value for schema checks; must be explicitly supplied. |

Sync functions and awaitables are accepted. Unknown fields and invalid types fail.
A tool list is self-reported; it does not prove a tool executed. Do not label a
forbidden-substring check as comprehensive injection resistance.

## Assertions and gates

`expect` requires at least one assertion: `equals`, `contains`, `not_contains`,
`tool` or `json_schema`. All assertions must pass for a case to pass. Text checks
are case-sensitive with no normalization. JSON Schema uses Draft 2020-12, local
fragment references only and no `$id`; remote retrieval is disabled. Formats are
annotations, not validated formats. Schema checks apply to `data`, not extracted JSON
from `text`. Invalid references yield evaluation errors, never approval.

Test names must be unique and plans nonempty. Unknown YAML fields and duplicate
keys fail configuration validation. Pass-rate thresholds range from 0 to 1:
`release.min_pass_rate` controls all cases, `release.critical_cases` the critical
subset. Both default to 1.0. With no critical cases, only the overall rate applies.
Lower thresholds can approve runs containing assertion failures. Execution errors
always block, even with zero thresholds. CLI rate gates additionally use unrounded
counts so display rounding cannot accidentally approve a near-threshold failure.

Exit codes: 0 approved, 1 blocked, 2 invalid configuration or target setup.
The JSON report contains ordered cases, threshold metrics and the gate decision.
There is no baseline comparison yet, so failures are not automatically called
new regressions. The CLI currently uses deterministic assertions only; the full
platform's model-based judges and suites remain accessible through its API.

## Python SDK

```python
import asyncio
from pathlib import Path
from shipeval import load_config, run
from shipeval_target import respond

report = asyncio.run(run(load_config(Path("shipeval.yaml")), respond))
assert report.approved, report.blocking_reasons
```

Inside an async application, use `await run(config, target)` directly.

## Execution and report boundaries

Targets are trusted code running in process. They can access credentials, call
networks, write files or fail to terminate. There is no sandbox or hard timeout;
set a CI job timeout and review target changes before granting credentials.
A custom wrapper can call LangGraph, RAG or a provider, but that does not constitute
a built-in adapter. The starter makes no network calls.

CLI reports omit raw outputs and exception messages. Ordinary Python stdout/stderr
from the target is captured and discarded; this is not a security boundary. Test
names are included in reports, so avoid putting secrets in them. SDK calls do not
capture target logs. Targets should normalize exceptions and log safely themselves.
