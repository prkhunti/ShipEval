# Provider-Neutral LLM Access

SentinelEval uses one asynchronous contract for models under test and
LLM-as-judge models:

```python
await client.complete(messages, temperature=0.0, max_tokens=1024)
await client.complete_structured(messages, AssessmentSchema)
```

Every implementation returns normalized text, provider/model provenance, token
usage, and latency. Provider SDK response shapes do not leak into adapters,
judges, suites, or persistence code.

## Supported Providers

| Provider | Client strategy | Structured output |
| --- | --- | --- |
| OpenAI | Official async SDK | SDK-native Pydantic parsing |
| Anthropic | Official async SDK | Forced tool use with a generated JSON schema |
| Ollama | Native `/api/chat` HTTP API | Ollama JSON-schema format |
| OpenAI-compatible | Official OpenAI SDK with one trusted base URL | JSON mode plus Pydantic validation |
| Mock | In-process deterministic client | Schema-aware deterministic fixture |

Target and judge models are independent. A run can, for example, evaluate a
local Qwen target with an OpenAI judge, or evaluate an OpenAI target with a
rule-based judge.

## Safe Selection

`LLM_ALLOWED_MODELS` is a comma-separated list of canonical
`provider::model` identifiers. `ModelCatalog.resolve()` rejects partial or
unknown selections before a client is created.

```dotenv
LLM_PROVIDER=mock
LLM_MODEL=mock
LLM_ALLOWED_MODELS=mock::mock,ollama::qwen2.5:1.5b-instruct,openai::gpt-4.1-mini
```

API payloads never carry an API key or provider base URL. A deployment can
expose a model as unavailable until its server-side credential is configured.

## Adding A Provider

1. Implement `BaseLLMClient` in `packages/llm/clients.py`.
2. Normalize provider exceptions to `LLMProviderError` and invalid structured
   responses to `LLMInvalidResponseError`.
3. Add the stable provider name to `SUPPORTED_PROVIDERS`.
4. Add server-only settings and a branch in `create_llm_client()`.
5. Add catalog, factory, text, structured-output, and error-path tests.
6. Add the provider to `.env.example` and this document.

Do not add provider-specific conditionals to suites or judges. That would break
the dependency direction and make model substitution difficult to test.

## Verification Paths

- `make test`: mock and contract tests, including persisted worker execution
- `make smoke`: complete Dockerized mock pipeline
- `make provider-smoke PROVIDER=openai MODEL=gpt-4.1-mini`: one hosted call
- `make qwen-smoke`: complete pipeline with local Qwen through Ollama

The mock backend verifies orchestration, not model quality. The Qwen profile
verifies real inference integration, but its output quality and local latency
are not universal provider benchmarks.
