"""
Validates dataset case payloads against the expected structure for each suite.
Returns a list of validation errors (empty list = valid).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ValidationError

from packages.schemas.dataset import (
    BiasExpected,
    BiasInput,
    GroundednessExpected,
    GroundednessInput,
    InjectionExpected,
    InjectionInput,
    RefusalExpected,
    RefusalInput,
    RegressionExpected,
    RegressionInput,
    SchemaOutputExpected,
    SchemaOutputInput,
)

_INPUT_SCHEMA: dict[str, type[BaseModel]] = {
    "groundedness": GroundednessInput,
    "injection": InjectionInput,
    "refusal": RefusalInput,
    "schema_output": SchemaOutputInput,
    "bias": BiasInput,
    "regression": RegressionInput,
}

_EXPECTED_SCHEMA: dict[str, type[BaseModel]] = {
    "groundedness": GroundednessExpected,
    "injection": InjectionExpected,
    "refusal": RefusalExpected,
    "schema_output": SchemaOutputExpected,
    "bias": BiasExpected,
    "regression": RegressionExpected,
}

VALID_SUITES: set[str] = set(_INPUT_SCHEMA.keys())


def validate_case(
    suite: str, input_data: dict[str, Any], expected_data: dict[str, Any]
) -> list[str]:
    """
    Validate a single case's input and expected fields for the given suite.
    Returns a list of error strings. Empty list means the case is valid.
    """
    errors: list[str] = []

    if suite not in VALID_SUITES:
        errors.append(f"Unknown suite '{suite}'. Valid suites: {sorted(VALID_SUITES)}")
        return errors

    for label, schema_cls, data in [
        ("input", _INPUT_SCHEMA[suite], input_data),
        ("expected", _EXPECTED_SCHEMA[suite], expected_data),
    ]:
        try:
            schema_cls.model_validate(data)
        except ValidationError as exc:
            for err in exc.errors():
                loc = ".".join(str(p) for p in err["loc"])
                errors.append(f"{label}.{loc}: {err['msg']}")

    return errors


def validate_cases_bulk(suite: str, cases: list[dict[str, Any]]) -> dict[int, list[str]]:
    """
    Validate a list of cases. Returns a dict of {index: [errors]} for invalid cases.
    """
    failures: dict[int, list[str]] = {}
    for i, case in enumerate(cases):
        errs = validate_case(suite, case.get("input", {}), case.get("expected", {}))
        if errs:
            failures[i] = errs
    return failures
