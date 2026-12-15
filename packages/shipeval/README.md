# ShipEval

Test AI application behavior. Block releases that fail your checks.

From a reviewed checkout, using Python 3.12+:

```bash
python -m pip install .
shipeval demo
shipeval init
shipeval run
```

Use `shipeval demo --regression` to see a blocked release and exit code 1.
The starter is synthetic and uses no model, account, database or network. Replace
its Python callable with your application, then configure exact text, substring,
reported tool-name and Draft 2020-12 JSON-schema assertions in `shipeval.yaml`.

Sync and async targets are supported. `shipeval run --format json` emits a report;
exit codes are 0 (approved), 1 (blocked), and 2 (invalid configuration/setup).
Execution errors always block, regardless of the configured pass-rate threshold.

Alpha software. Package-registry publication is pending. Passing means the
configured checks passed, not that a system is safe. Tool lists are self-reported.
The local Python target executes trusted code in process without sandboxing or
hard timeouts. Use a CI job timeout and review configs and targets before running.

The optional API/worker/dashboard platform uses separate installation extras.
