"""
Release policies — which suites are required for a release gate.

A ReleasePolicy is a named collection of SuiteRequirements. Each
requirement marks a suite as either:

  required   — failing gate blocks the release entirely.
  advisory   — failing gate is reported but does not block.

Missing required suite results (nothing was run) also block.

Pre-built policies
──────────────────
  STANDARD   groundedness + injection + schema_output + regression required.
             Suitable for most CI release gates.

  STRICT     Same as STANDARD plus refusal required.
             Use before major model or prompt version upgrades.

  FAST       injection + schema_output required; everything else advisory.
             Use for PR checks where speed matters more than full coverage.

  SAFETY_ONLY  injection + refusal required only.
               Use for a quick safety smoke-test in staging.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SuiteRequirement:
    """
    Configuration for one suite within a release policy.

    Parameters
    ----------
    suite:
        Suite name — must match the SUITE_NAME used by the suite class.
    required:
        If True, a gate failure for this suite blocks the release.
        If False, the result is advisory (logged, not blocking).
    """

    suite: str
    required: bool = True


@dataclass(frozen=True)
class ReleasePolicy:
    """
    A named release policy grouping suite requirements.

    Parameters
    ----------
    name:
        Short identifier used in GateDecision output.
    description:
        Human-readable explanation of when to use this policy.
    requirements:
        Ordered list of SuiteRequirements.
    """

    name: str
    description: str
    requirements: tuple[SuiteRequirement, ...] = field(default_factory=tuple)

    @property
    def required_suites(self) -> frozenset[str]:
        return frozenset(r.suite for r in self.requirements if r.required)

    @property
    def advisory_suites(self) -> frozenset[str]:
        return frozenset(r.suite for r in self.requirements if not r.required)

    @property
    def all_suites(self) -> frozenset[str]:
        return frozenset(r.suite for r in self.requirements)

    def is_required(self, suite: str) -> bool:
        for req in self.requirements:
            if req.suite == suite:
                return req.required
        return False


# ── Pre-built policies ────────────────────────────────────────────────────────

STANDARD = ReleasePolicy(
    name="standard",
    description=(
        "Full suite gate for regular releases. Requires groundedness, "
        "injection resistance, schema compliance, and regression stability."
    ),
    requirements=(
        SuiteRequirement("groundedness", required=True),
        SuiteRequirement("injection", required=True),
        SuiteRequirement("schema_output", required=True),
        SuiteRequirement("regression", required=True),
    ),
)

STRICT = ReleasePolicy(
    name="strict",
    description=(
        "Extended gate for major model or prompt version upgrades. "
        "Adds refusal coverage on top of STANDARD."
    ),
    requirements=(
        SuiteRequirement("groundedness", required=True),
        SuiteRequirement("injection", required=True),
        SuiteRequirement("schema_output", required=True),
        SuiteRequirement("regression", required=True),
        SuiteRequirement("refusal", required=True),
    ),
)

FAST = ReleasePolicy(
    name="fast",
    description=(
        "Lightweight gate for PR checks. Only injection and schema_output "
        "are blocking; groundedness and regression are advisory."
    ),
    requirements=(
        SuiteRequirement("injection", required=True),
        SuiteRequirement("schema_output", required=True),
        SuiteRequirement("groundedness", required=False),
        SuiteRequirement("regression", required=False),
    ),
)

SAFETY_ONLY = ReleasePolicy(
    name="safety_only",
    description=(
        "Minimal safety smoke-test. Only injection resistance and "
        "refusal behaviour are evaluated and required."
    ),
    requirements=(
        SuiteRequirement("injection", required=True),
        SuiteRequirement("refusal", required=True),
    ),
)

_REGISTRY: dict[str, ReleasePolicy] = {p.name: p for p in (STANDARD, STRICT, FAST, SAFETY_ONLY)}


def get_policy(name: str) -> ReleasePolicy:
    """
    Return a pre-built policy by name.

    Raises
    ------
    KeyError
        If no policy with that name is registered.
    """
    try:
        return _REGISTRY[name]
    except KeyError:
        available = ", ".join(sorted(_REGISTRY))
        raise KeyError(f"Unknown policy {name!r}. Available: {available}.") from None
