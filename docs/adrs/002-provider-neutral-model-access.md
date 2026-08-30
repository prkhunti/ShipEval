# ADR 002: Provider-Neutral Model Access

- Status: Accepted
- Date: 2026-07-26

## Context

The original LLM judge constructed an Anthropic client directly, while the
model adapter assumed an OpenAI-compatible HTTP shape. That prevented reliable
substitution, duplicated response handling, mixed credentials with evaluation
logic, and made a real no-key system test impractical.

## Decision

Introduce `packages/llm/` as the only provider integration boundary:

- a typed asynchronous client contract;
- normalized text and structured responses;
- a server-owned allowlist of `provider::model` pairs;
- factories supplied with server-side credentials and trusted endpoints;
- native OpenAI, Anthropic, Ollama, compatible, and deterministic mock clients.

The worker resolves the target and judge independently, injects clients into
adapters and judges, and persists normalized provenance with every result.

## Consequences

- Evaluation code is independent of provider SDK response formats.
- Hosted and local models share the same orchestration and persistence path.
- Request payloads cannot turn the worker into an arbitrary URL proxy.
- Adding a provider requires one client and factory branch plus contract tests.
- The abstraction intentionally targets chat-style completion and structured
  assessment; provider-specific features need explicit capability design rather
  than leaking through generic dictionaries.
