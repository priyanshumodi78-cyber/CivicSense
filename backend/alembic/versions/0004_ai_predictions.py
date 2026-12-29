"""Add issue_predictions and prediction_review_logs tables for Phase 4 Hybrid AI/ML.

Revision ID: 0004_ai_predictions
Revises: 0003_security_hardening
Create Date: 2026-12-29 13:05:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_ai_predictions"
down_revision: str | None = "0003_security_hardening"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

issue_severity_enum = postgresql.ENUM(
    "low",
    "medium",
    "high",
    "critical",
    name="issue_severity",
    create_type=False,
)


def upgrade() -> None:
    op.create_table(
        "issue_predictions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "issue_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("civic_issues.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "predicted_category_id",
            sa.SmallInteger(),
            sa.ForeignKey("issue_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("predicted_severity", issue_severity_enum, nullable=True),
        sa.Column("severity_uncertainty", sa.String(length=32), nullable=True),
        sa.Column("image_prediction", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("text_prediction", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("overall_confidence", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("prediction_mode", sa.String(length=32), nullable=False),
        sa.Column("prediction_status", sa.String(length=32), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "requires_human_review",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("is_latest", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "review_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
        sa.Column(
            "reviewed_category_id",
            sa.SmallInteger(),
            sa.ForeignKey("issue_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reviewed_severity", issue_severity_enum, nullable=True),
        sa.Column(
            "reviewed_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "overall_confidence IS NULL OR (overall_confidence >= 0 AND overall_confidence <= 1)",
            name="chk_issue_predictions_confidence",
        ),
        sa.CheckConstraint(
            "prediction_status IN ('pending', 'completed', 'partial', 'failed', 'unavailable')",
            name="chk_issue_predictions_status",
        ),
        sa.CheckConstraint(
            "prediction_mode IN ('trained', 'development_baseline', 'unavailable')",
            name="chk_issue_predictions_mode",
        ),
        sa.CheckConstraint(
            "review_status IN ('pending', 'accepted', 'corrected', 'rejected')",
            name="chk_issue_predictions_review_status",
        ),
    )
    op.create_index(
        "idx_issue_predictions_issue_created",
        "issue_predictions",
        ["issue_id", "created_at"],
    )
    op.create_index(
        "idx_issue_predictions_issue_latest",
        "issue_predictions",
        ["issue_id", "is_latest"],
    )
    op.create_index(
        "idx_issue_predictions_review_status",
        "issue_predictions",
        ["review_status"],
    )

    op.create_table(
        "prediction_review_logs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "prediction_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("issue_predictions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "issue_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("civic_issues.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column(
            "reviewed_category_id",
            sa.SmallInteger(),
            sa.ForeignKey("issue_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reviewed_severity", issue_severity_enum, nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "reviewed_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "decision IN ('accepted', 'corrected', 'rejected')",
            name="chk_prediction_review_logs_decision",
        ),
    )
    op.create_index(
        "idx_prediction_review_logs_prediction_id",
        "prediction_review_logs",
        ["prediction_id"],
    )
    op.create_index(
        "idx_prediction_review_logs_issue_id",
        "prediction_review_logs",
        ["issue_id"],
    )


def downgrade() -> None:
    op.drop_index("idx_prediction_review_logs_issue_id", table_name="prediction_review_logs")
    op.drop_index("idx_prediction_review_logs_prediction_id", table_name="prediction_review_logs")
    op.drop_table("prediction_review_logs")

    op.drop_index("idx_issue_predictions_review_status", table_name="issue_predictions")
    op.drop_index("idx_issue_predictions_issue_latest", table_name="issue_predictions")
    op.drop_index("idx_issue_predictions_issue_created", table_name="issue_predictions")
    op.drop_table("issue_predictions")
