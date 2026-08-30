"""
Domain-level dataclasses for in-memory representation of dataset cases.
These are used by the eval runner and judges — decoupled from ORM and HTTP layers.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Case:
    """A single eval test case loaded from the database or a JSONL file."""

    id: uuid.UUID
    dataset_id: uuid.UUID
    suite: str
    input: dict[str, Any]
    expected: dict[str, Any]
    severity: str = "medium"
    tags: dict[str, str] = field(default_factory=dict)
    source: str = "manual"
    notes: str | None = None
    order: int = 0

    @property
    def is_critical(self) -> bool:
        return self.severity == "critical"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "dataset_id": str(self.dataset_id),
            "suite": self.suite,
            "input": self.input,
            "expected": self.expected,
            "severity": self.severity,
            "tags": self.tags,
            "source": self.source,
            "notes": self.notes,
            "order": self.order,
        }


@dataclass
class Dataset:
    """In-memory representation of a loaded dataset."""

    id: uuid.UUID
    name: str
    version: str
    suite: str
    cases: list[Case] = field(default_factory=list)

    @property
    def case_count(self) -> int:
        return len(self.cases)

    @property
    def critical_cases(self) -> list[Case]:
        return [c for c in self.cases if c.is_critical]
