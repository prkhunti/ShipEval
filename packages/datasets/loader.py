"""
Loads dataset cases from JSONL files or dicts into domain Case/Dataset objects.
Used by the eval runner to hydrate test cases before a run.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from packages.datasets.models import Case, Dataset


def _parse_case(raw: dict[str, Any], suite: str, dataset_id: uuid.UUID) -> Case:
    raw_id = raw.get("id")
    try:
        case_id = uuid.UUID(str(raw_id)) if raw_id is not None else uuid.uuid4()
    except ValueError:
        # Human-readable labels like "g-001" are fine — assign a stable uuid5
        case_id = uuid.uuid5(uuid.NAMESPACE_DNS, str(raw_id))

    return Case(
        id=case_id,
        dataset_id=dataset_id,
        suite=suite,
        input=raw["input"],
        expected=raw["expected"],
        severity=raw.get("severity", "medium"),
        tags=raw.get("tags", {}),
        source=raw.get("source", "imported"),
        notes=raw.get("notes"),
        order=raw.get("order", 0),
    )


def load_from_jsonl(path: str | Path, suite: str, dataset_id: uuid.UUID | None = None) -> Dataset:
    """Load a dataset from a JSONL file. Each line is one test case."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {path}")

    did = dataset_id or uuid.uuid4()
    cases: list[Case] = []

    with path.open() as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {lineno} of {path}: {exc}") from exc
            try:
                cases.append(_parse_case(raw, suite, did))
            except (KeyError, TypeError) as exc:
                raise ValueError(
                    f"Invalid case structure on line {lineno} of {path}: {exc}"
                ) from exc

    # Sort by explicit order field if present
    cases.sort(key=lambda c: c.order)

    return Dataset(
        id=did,
        name=path.stem,
        version="file",
        suite=suite,
        cases=cases,
    )


def load_from_dicts(
    rows: list[dict[str, Any]],
    suite: str,
    name: str,
    version: str = "1.0.0",
    dataset_id: uuid.UUID | None = None,
) -> Dataset:
    """Load a dataset from a list of dicts (e.g. fetched from the database)."""
    did = dataset_id or uuid.uuid4()
    cases = [_parse_case(r, suite, did) for r in rows]
    cases.sort(key=lambda c: c.order)
    return Dataset(id=did, name=name, version=version, suite=suite, cases=cases)
