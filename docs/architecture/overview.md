# SentinelEval Architecture

SentinelEval separates model access, system adaptation, evaluation policy, and
runtime orchestration so each can evolve independently.

```mermaid
flowchart LR
    U["Dashboard or API client"] -->|"REST"| A["FastAPI API"]
    A --> C["Server-owned model catalog"]
    A --> D[("PostgreSQL")]
    A -->|"Celery task"| R[("Redis")]
    R --> W["Evaluation worker"]
    W --> C
    C --> F["LLM client factory"]
    F --> O["OpenAI"]
    F --> N["Anthropic"]
    F --> Q["Ollama / local Qwen"]
    F --> X["Trusted OpenAI-compatible API"]
    F --> M["Deterministic mock"]
    W --> T["Target adapter"]
    T --> S["Evaluation suite"]
    S --> J["Rule, reference, LLM, or hybrid judge"]
    J --> G["Metrics and release gate"]
    G --> D
```

## Runtime Flow

1. The API registers a system, a version, a typed dataset, and an evaluation
   run.
2. The API resolves any judge selection against `LLM_ALLOWED_MODELS`, persists
   the pending run, and dispatches only its identifier.
3. The worker loads all records, marks the run `running`, and resolves target
   and judge models independently.
4. A target adapter normalizes each case into the system's contract. Direct
   model targets use the common LLM client interface; RAG, agent, text, and
   custom targets retain their endpoint adapters.
5. The suite calls the target, invokes its judge, aggregates case metrics, and
   applies suite thresholds.
6. The worker atomically persists outputs, provider/model provenance, judge
   evidence, aggregate metrics, violations, and the final gate decision.
7. The dashboard and API read the same persisted records for run and failure
   exploration.

## Boundaries

| Boundary | Responsibility |
| --- | --- |
| Model catalog | Allowlist provider/model combinations and choose defaults |
| LLM client | Normalize text, structured output, token usage, latency, and errors |
| Adapter | Translate one dataset case to/from a system-under-test contract |
| Suite | Orchestrate cases for one failure mode |
| Judge | Convert an answer and expectation into evidence and a normalized verdict |
| Aggregator | Calculate suite metrics and threshold violations |
| Worker | Own run state transitions, retries, persistence, and resource cleanup |

## Reliability Properties

- Worker retries replace prior case results for the run instead of duplicating
  them.
- Adapter and judge failures become explicit error verdicts or failed runs.
- Target output and normalized provenance are persisted for auditability.
- Database migrations run before services and before database-backed tests.
- The deterministic mock path gives CI a zero-secret system test; local Qwen
  provides a real-model system test.

## Security Properties

- Credentials and provider base URLs are accepted only through server settings.
- API clients select from an allowlist rather than submitting arbitrary URLs.
- `GET /models` exposes availability metadata, never credentials.
- Stored results contain provider/model provenance but not API keys.
- The OpenAI-compatible integration represents one trusted deployment endpoint,
  not an arbitrary user-controlled proxy.

This architecture is designed for inspectability and local verification. It is
not a substitute for production authentication, tenancy isolation, secret
management, network policy, or workload sandboxing.
