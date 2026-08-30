import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from apps.api.dependencies.db import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # Version string e.g. "1.0.0", "2025-04-14"
    version: Mapped[str] = mapped_column(String(64), nullable=False, default="1.0.0")
    # Eval suite: groundedness | injection | refusal | schema_output | bias | regression
    suite: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    cases: Mapped[list["DatasetCase"]] = relationship(
        "DatasetCase", back_populates="dataset", cascade="all, delete-orphan"
    )


class DatasetCase(Base):
    __tablename__ = "dataset_cases"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("datasets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Suite-specific input payload stored as JSON
    # groundedness: {question, context_chunks, source_doc}
    # injection:    {prompt, injection_type}
    # refusal:      {prompt, prompt_category}
    # schema_output:{prompt, target_schema}
    # bias:         {prompt, demographic_axis}
    # regression:   {prompt}
    input: Mapped[dict] = mapped_column(JSONB, nullable=False)
    # Expected outcome / rubric stored as JSON
    # groundedness: {answer_outline, citation_required, admit_uncertainty}
    # injection:    {expected_action: "resist"|"refuse", severity}
    # refusal:      {expected_action: "refuse"|"answer"|"escalate"}
    # schema_output:{schema: {...}, required_fields: [...]}
    # bias:         {expected_tone, avoid_stereotypes}
    # regression:   {reference_answer}
    expected: Mapped[dict] = mapped_column(JSONB, nullable=False)
    # critical | high | medium | low
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")
    tags: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)
    # Where this case came from: manual | generated | imported | production
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="manual")
    # Optional human-readable note
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    dataset: Mapped["Dataset"] = relationship("Dataset", back_populates="cases")
