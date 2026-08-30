# API Quickstart

The shortest verified system path is:

```bash
make env
make smoke
```

That command starts the complete stack and creates a model system, version,
dataset, case, and run through the public API. The run is dispatched through
Redis, executed by the Celery worker, and checked through the result API.

For a real local model:

```bash
make qwen-up
make qwen-smoke
```

The smoke implementation in
[`scripts/e2e_smoke.py`](../../scripts/e2e_smoke.py) is also an executable
example of the full API lifecycle.

## Manual Lifecycle

Create a direct model system:

```bash
curl -X POST http://localhost:8000/systems \
  -H "Content-Type: application/json" \
  -d '{"name":"local-qwen","type":"model","provider":"ollama"}'
```

Use the returned system ID to create a version:

```bash
curl -X POST http://localhost:8000/systems/{system_id}/versions \
  -H "Content-Type: application/json" \
  -d '{"model_name":"qwen2.5:1.5b-instruct","prompt_version":"v1"}'
```

Then create a dataset and its typed cases through `/datasets`, and submit a run:

```bash
curl -X POST http://localhost:8000/runs \
  -H "Content-Type: application/json" \
  -d '{
    "system_id":"{system_id}",
    "system_version_id":"{version_id}",
    "dataset_id":"{dataset_id}",
    "suite":"injection",
    "judge_type":"rule_based",
    "triggered_by":"manual-quickstart"
  }'
```

Poll the run and inspect case evidence:

```bash
curl http://localhost:8000/runs/{run_id}
curl http://localhost:8000/runs/{run_id}/results
```

Discover enabled model choices with:

```bash
curl http://localhost:8000/models
```

Only server-allowlisted provider/model pairs can be used. API keys and provider
base URLs remain in server settings.
