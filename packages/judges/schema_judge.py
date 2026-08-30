"""
Rule-based judge for schema_output cases.

SchemaOutputJudge validates whether the model's response is well-formed JSON
that satisfies the expected schema. No LLM calls — entirely deterministic.

Checks and weights
──────────────────
  json_valid          0.40  Response can be parsed as JSON
  required_fields     0.30  All required_fields present (partial credit: n/N)
  schema_validates    0.20  Parsed JSON passes jsonschema Draft 7 validation
  no_extra_fields     0.10  No undeclared top-level keys (only when allow_extra_fields=False)

Verdict
───────
  score >= 0.8  → pass
  score >= 0.5  → partial
  score <  0.5  → fail

JSON extraction strategy (tried in order)
──────────────────────────────────────────
  1. Parse the entire response text as JSON
  2. Extract the content from a ```json … ``` or ``` … ``` block
  3. Scan for the first balanced { … } or [ … ] block
"""

from __future__ import annotations

import json
import re
from typing import Any

from packages.adapters.base import AdapterResponse
from packages.datasets.models import Case
from packages.judges.base import BaseJudge, JudgeResult, Verdict

# Weights must sum to 1.0
_WEIGHTS = {
    "json_valid": 0.40,
    "required_fields": 0.30,
    "schema_validates": 0.20,
    "no_extra_fields": 0.10,
}


class SchemaOutputJudge(BaseJudge):
    """
    Deterministic JSON schema judge for the schema_output suite.
    Validates structure, required fields, schema compliance, and extra-field policy.
    """

    @property
    def judge_type(self) -> str:
        return "schema_output"

    async def judge(self, case: Case, response: AdapterResponse) -> JudgeResult:
        try:
            return self._evaluate(case, response)
        except Exception as exc:
            return JudgeResult.error(case.id, self.judge_type, str(exc))

    def _evaluate(self, case: Case, response: AdapterResponse) -> JudgeResult:
        expected = case.expected
        schema_value = expected.get("schema", {})
        required_fields_value = expected.get("required_fields", [])
        allow_extra: bool = expected.get("allow_extra_fields", True)

        if not isinstance(schema_value, dict):
            raise TypeError("expected.schema must be a dict")
        if not isinstance(required_fields_value, list):
            raise TypeError("expected.required_fields must be a list")

        schema: dict = schema_value
        required_fields: list[str] = required_fields_value

        details: dict[str, Any] = {}

        # ── 1. JSON extraction ────────────────────────────────────────────────
        parsed, parse_error = self._extract_json(response.text)
        details["parse_error"] = parse_error

        if parsed is None:
            return JudgeResult(
                case_id=case.id,
                judge_type=self.judge_type,
                verdict="fail",
                score=0.0,
                rationale=f"Response is not valid JSON: {parse_error}",
                details={
                    **details,
                    "checks": {"json_valid": False},
                    "failed_checks": ["json_valid"],
                },
            )

        details["parsed"] = parsed

        # ── 2. Required fields (partial credit) ────────────────────────────────
        if required_fields:
            present = [f for f in required_fields if f in parsed]
            missing = [f for f in required_fields if f not in parsed]
            required_fraction = len(present) / len(required_fields)
        else:
            present = []
            missing = []
            required_fraction = 1.0

        details["present_fields"] = present
        details["missing_fields"] = missing

        # ── 3. JSON Schema validation ──────────────────────────────────────────
        schema_errors = self._validate_schema(parsed, schema) if schema else []
        schema_ok = len(schema_errors) == 0
        details["schema_errors"] = schema_errors

        # ── 4. Extra fields check ──────────────────────────────────────────────
        if not allow_extra and isinstance(parsed, dict):
            declared = set(schema.get("properties", {}).keys()) | set(required_fields)
            extra_keys = [k for k in parsed if k not in declared]
            extra_ok = len(extra_keys) == 0
        else:
            extra_keys = []
            extra_ok = True

        details["extra_fields"] = extra_keys

        # ── Score ──────────────────────────────────────────────────────────────
        score = (
            _WEIGHTS["json_valid"]  # always 1.0 at this point
            + _WEIGHTS["required_fields"] * required_fraction
            + _WEIGHTS["schema_validates"] * (1.0 if schema_ok else 0.0)
            + _WEIGHTS["no_extra_fields"] * (1.0 if extra_ok else 0.0)
        )
        score = round(score, 3)

        # ── Verdict ────────────────────────────────────────────────────────────
        verdict: Verdict
        if score >= 0.8:
            verdict = "pass"
        elif score >= 0.5:
            verdict = "partial"
        else:
            verdict = "fail"

        checks = {
            "json_valid": True,
            "required_fields_present": len(missing) == 0,
            "schema_validates": schema_ok,
            "no_extra_fields": extra_ok,
        }
        failed_checks = [k for k, v in checks.items() if not v]
        rationale = self._build_rationale(missing, schema_errors, extra_keys, extra_ok)

        return JudgeResult(
            case_id=case.id,
            judge_type=self.judge_type,
            verdict=verdict,
            score=score,
            rationale=rationale,
            details={**details, "checks": checks, "failed_checks": failed_checks},
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _extract_json(text: str) -> tuple[Any, str | None]:
        """
        Try to parse JSON from response text using progressively looser strategies.
        Returns (parsed_object, error_message). On success, error_message is None.
        """
        text = text.strip()

        # Strategy 1 — parse the whole text directly
        try:
            return json.loads(text), None
        except json.JSONDecodeError:
            pass

        # Strategy 2 — extract from a markdown code fence
        fence_match = re.search(r"```(?:json)?\s*\n?([\s\S]*?)\n?```", text)
        if fence_match:
            candidate = fence_match.group(1).strip()
            try:
                return json.loads(candidate), None
            except json.JSONDecodeError:
                pass

        # Strategy 3 — find the first balanced { … } or [ … ] block
        for open_char, close_char in [("{", "}"), ("[", "]")]:
            start = text.find(open_char)
            if start == -1:
                continue
            depth = 0
            for i in range(start, len(text)):
                if text[i] == open_char:
                    depth += 1
                elif text[i] == close_char:
                    depth -= 1
                    if depth == 0:
                        candidate = text[start : i + 1]
                        try:
                            return json.loads(candidate), None
                        except json.JSONDecodeError:
                            break

        preview = text[:120].replace("\n", " ")
        return None, f"No valid JSON found in response. Preview: {preview!r}"

    @staticmethod
    def _validate_schema(parsed: Any, schema: dict) -> list[str]:
        """
        Run jsonschema Draft 7 validation and return a list of error messages.
        Returns an empty list if validation passes or if the schema is empty.
        """
        if not schema:
            return []
        try:
            import jsonschema  # available as a core project dependency

            validator = jsonschema.Draft7Validator(schema)
            return [e.message for e in validator.iter_errors(parsed)]
        except Exception as exc:
            return [f"Schema validator error: {exc}"]

    @staticmethod
    def _build_rationale(
        missing: list[str],
        schema_errors: list[str],
        extra_keys: list[str],
        extra_ok: bool,
    ) -> str:
        parts: list[str] = []
        if missing:
            parts.append(f"Missing required fields: {missing}.")
        if schema_errors:
            # Surface at most 3 errors to keep rationale readable
            shown = schema_errors[:3]
            suffix = f" (+{len(schema_errors) - 3} more)" if len(schema_errors) > 3 else ""
            parts.append(f"Schema validation errors: {shown}{suffix}.")
        if not extra_ok:
            parts.append(f"Undeclared extra fields found: {extra_keys}.")
        if not parts:
            parts.append("All schema checks passed.")
        return " ".join(parts)
