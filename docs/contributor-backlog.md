# Starter contribution tasks

These are local proposals, not published GitHub issues. Discuss adapter contracts
before implementation and use redistributable synthetic data.

| Task | Suggested labels | Acceptance criteria |
| --- | --- | --- |
| Add failing starter walkthrough | good first issue, documentation | A deliberate change exits 1 and identifies failed checks. |
| Add async target example | good first issue, documentation | Runs without network and shows SDK use. |
| Add local schema-reference recipe | good first issue, documentation | Valid and missing reference behavior documented. |
| Add no-critical-cases example | good first issue, testing | Overall gate works without inventing critical evidence. |
| Add schema format explanation | good first issue, documentation | Distinguish annotations from enforced constraints. |
| Add JUnit reporter | integration | XML-safe names, separate failures/errors, no raw output leak. |
| Create pytest plugin | integration | Reuse runner and preserve ordinary pytest exit behavior. |
| Add generic HTTP adapter | integration | Timeouts, status errors and response mapping tested. |
| Add OpenAI-compatible target | provider | Preserve model provenance and redact credentials. |
| Add Anthropic target | provider | Normalize output and failures without exposing SDK details. |
| Add Ollama target | provider | Local synthetic smoke recipe and explicit model setup. |
| Add LangGraph recipe | integration | Show state/output mapping with a deterministic fake graph. |
| Add RAG recipe | integration | Capture context and answer without asserting unsupported entailment. |
| Specify MCP adapter | integration | Distinguish recorded invocations from self-reported tool names. |
| Design baseline comparison | benchmark | Define changed, removed and added cases before thresholds. |
| Calibrate a semantic judge | benchmark | Licensed labels, agreement metrics and uncertainty limits. |
