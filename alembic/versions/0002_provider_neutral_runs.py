"""add provider-neutral model and judge provenance

Revision ID: 0002_provider_neutral_runs
Revises: 0001_initial_schema
Create Date: 2026-07-26
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0002_provider_neutral_runs"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add provider and asynchronous run provenance columns."""
    op.add_column("systems", sa.Column("provider", sa.String(length=64), nullable=True))
    op.add_column(
        "eval_runs",
        sa.Column("judge_provider", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "eval_runs",
        sa.Column("judge_model", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "eval_runs",
        sa.Column("task_id", sa.String(length=255), nullable=True),
    )
    op.add_column("eval_runs", sa.Column("error_message", sa.Text(), nullable=True))
    op.add_column(
        "eval_case_results",
        sa.Column("output_text", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "eval_case_results",
        sa.Column(
            "response_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    """Remove provider and asynchronous run provenance columns."""
    op.drop_column("eval_case_results", "response_metadata")
    op.drop_column("eval_case_results", "output_text")
    op.drop_column("eval_runs", "error_message")
    op.drop_column("eval_runs", "task_id")
    op.drop_column("eval_runs", "judge_model")
    op.drop_column("eval_runs", "judge_provider")
    op.drop_column("systems", "provider")
