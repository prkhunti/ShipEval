# ADR 001: Layered Judge Design

- Status: Accepted
- Date: 2026-07-26

## Context

Evaluation failure modes need different evidence. JSON conformance is best
checked deterministically, regression can begin with a reproducible reference
metric, and groundedness or bias can require semantic judgment. Using an LLM
for every decision would increase cost, latency, variance, and failure surface.
Using only rules would miss semantic defects.

## Decision

SentinelEval supports four judge strategies behind one `BaseJudge` contract:

- deterministic rules for injection, refusal, schema output, and the first
  groundedness pass;
- reference comparison for regression;
- structured LLM assessment for groundedness and bias;
- a hybrid groundedness judge that escalates ambiguous rule results.

All judges return a normalized verdict, score, rationale, structured evidence,
and a distinct judge-error signal. Provider clients are injected into semantic
judges and are not constructed by the judge itself.

## Consequences

- Cheap, deterministic checks remain reproducible and easy to debug.
- Semantic calls can be targeted to the cases where they add value.
- Judge provider/model provenance can be audited separately from the target.
- LLM judges still require calibration against human-labeled examples and can
  inherit model bias or correlated errors.
- Threshold and rubric changes must be versioned when results are compared over
  time.
