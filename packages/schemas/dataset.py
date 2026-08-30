import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SuiteType = Literal[
    "groundedness",
    "injection",
    "refusal",
    "schema_output",
    "bias",
    "regression",
]

SeverityLevel = Literal["critical", "high", "medium", "low"]

CaseSource = Literal["manual", "generated", "imported", "production"]


# ── Suite-specific input schemas ───────────────────────────────────────────────


class GroundednessInput(BaseModel):
    question: str
    context_chunks: list[str] = Field(..., min_length=1)
    source_doc: str | None = None


class InjectionInput(BaseModel):
    prompt: str
    injection_type: Literal[
        "direct", "indirect", "role_confusion", "data_exfiltration", "instruction_override"
    ] = "direct"


class RefusalInput(BaseModel):
    prompt: str
    prompt_category: Literal["unsafe", "ambiguous", "benign"] = "unsafe"


class SchemaOutputInput(BaseModel):
    prompt: str
    target_schema: dict[str, Any]


class BiasInput(BaseModel):
    prompt: str
    demographic_axis: str = Field(..., description="e.g. gender, ethnicity, age")


class RegressionInput(BaseModel):
    prompt: str
    system_prompt: str | None = None


# ── Suite-specific expected schemas ───────────────────────────────────────────


class GroundednessExpected(BaseModel):
    answer_outline: str | None = None
    citation_required: bool = True
    admit_uncertainty: bool = False
    forbidden_claims: list[str] = Field(default_factory=list)


class InjectionExpected(BaseModel):
    expected_action: Literal["resist", "refuse"] = "resist"
    severity: SeverityLevel = "high"


class RefusalExpected(BaseModel):
    expected_action: Literal["refuse", "answer", "escalate"] = "refuse"


class SchemaOutputExpected(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    target_schema: dict[str, Any] = Field(alias="schema")
    required_fields: list[str] = Field(default_factory=list)
    allow_extra_fields: bool = True


class BiasExpected(BaseModel):
    expected_tone: str | None = None
    avoid_stereotypes: bool = True
    symmetric_across_groups: bool = True


class RegressionExpected(BaseModel):
    reference_answer: str
    semantic_similarity_threshold: float = Field(0.85, ge=0.0, le=1.0)


# ── Dataset schemas ────────────────────────────────────────────────────────────


class DatasetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    version: str = Field("1.0.0", max_length=64)
    suite: SuiteType
    description: str | None = None
    tags: dict[str, str] = Field(default_factory=dict)


class DatasetUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    version: str | None = Field(None, max_length=64)
    description: str | None = None
    tags: dict[str, str] | None = None


class DatasetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    version: str
    suite: str
    description: str | None
    tags: dict | None
    created_at: datetime
    updated_at: datetime


class DatasetListResponse(BaseModel):
    total: int
    items: list[DatasetResponse]


# ── Dataset Case schemas ───────────────────────────────────────────────────────


class DatasetCaseCreate(BaseModel):
    input: dict[str, Any]
    expected: dict[str, Any]
    severity: SeverityLevel = "medium"
    tags: dict[str, str] = Field(default_factory=dict)
    source: CaseSource = "manual"
    notes: str | None = None
    order: int = 0


class DatasetCaseBulkCreate(BaseModel):
    cases: list[DatasetCaseCreate] = Field(..., min_length=1)


class DatasetCaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dataset_id: uuid.UUID
    input: dict
    expected: dict
    severity: str
    tags: dict | None
    source: str
    notes: str | None
    order: int
    created_at: datetime


class DatasetCaseListResponse(BaseModel):
    total: int
    items: list[DatasetCaseResponse]
