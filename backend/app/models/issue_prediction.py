"""AI prediction and human review audit ORM models (kept strictly separate from verified issue data)."""

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.enums import IssueSeverity

if TYPE_CHECKING:
    from app.models.civic_issue import CivicIssue
    from app.models.issue_category import IssueCategory
    from app.models.user import User


class IssuePrediction(Base):
    """Historical hybrid AI/ML prediction record linked to a CivicIssue."""

    __tablename__ = "issue_predictions"
    __table_args__ = (
        CheckConstraint(
            "overall_confidence IS NULL OR (overall_confidence >= 0 AND overall_confidence <= 1)",
            name="chk_issue_predictions_confidence",
        ),
        CheckConstraint(
            "prediction_status IN ('pending', 'completed', 'partial', 'failed', 'unavailable')",
            name="chk_issue_predictions_status",
        ),
        CheckConstraint(
            "prediction_mode IN ('trained', 'development_baseline', 'unavailable')",
            name="chk_issue_predictions_mode",
        ),
        CheckConstraint(
            "review_status IN ('pending', 'accepted', 'corrected', 'rejected')",
            name="chk_issue_predictions_review_status",
        ),
        Index("idx_issue_predictions_issue_created", "issue_id", "created_at"),
        Index("idx_issue_predictions_issue_latest", "issue_id", "is_latest"),
        Index("idx_issue_predictions_review_status", "review_status"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=func.gen_random_uuid(),
    )
    issue_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("civic_issues.id", ondelete="CASCADE"),
        nullable=False,
    )
    predicted_category_id: Mapped[int | None] = mapped_column(
        SmallInteger,
        ForeignKey("issue_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    predicted_severity: Mapped[IssueSeverity | None] = mapped_column(
        SAEnum(
            IssueSeverity,
            name="issue_severity",
            values_callable=lambda obj: [item.value for item in obj],
            create_type=False,
        ),
        nullable=True,
    )
    severity_uncertainty: Mapped[str | None] = mapped_column(String(32), nullable=True)
    image_prediction: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    text_prediction: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    overall_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    prediction_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    prediction_status: Mapped[str] = mapped_column(String(32), nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    requires_human_review: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )
    is_latest: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    # Human verification fields (stored separately from original AI outputs).
    review_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
        server_default="pending",
    )
    reviewed_category_id: Mapped[int | None] = mapped_column(
        SmallInteger,
        ForeignKey("issue_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_severity: Mapped[IssueSeverity | None] = mapped_column(
        SAEnum(
            IssueSeverity,
            name="issue_severity",
            values_callable=lambda obj: [item.value for item in obj],
            create_type=False,
        ),
        nullable=True,
    )
    reviewed_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    issue: Mapped["CivicIssue"] = relationship()
    predicted_category: Mapped["IssueCategory | None"] = relationship(
        foreign_keys=[predicted_category_id]
    )
    reviewed_category: Mapped["IssueCategory | None"] = relationship(
        foreign_keys=[reviewed_category_id]
    )
    reviewer: Mapped["User | None"] = relationship(foreign_keys=[reviewed_by])
    review_logs: Mapped[list["PredictionReviewLog"]] = relationship(
        back_populates="prediction",
        cascade="all, delete-orphan",
        order_by="PredictionReviewLog.created_at",
    )


class PredictionReviewLog(Base):
    """Append-only audit trail of human reviews over AI predictions."""

    __tablename__ = "prediction_review_logs"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('accepted', 'corrected', 'rejected')",
            name="chk_prediction_review_logs_decision",
        ),
        Index("idx_prediction_review_logs_prediction_id", "prediction_id"),
        Index("idx_prediction_review_logs_issue_id", "issue_id"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=func.gen_random_uuid(),
    )
    prediction_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("issue_predictions.id", ondelete="CASCADE"),
        nullable=False,
    )
    issue_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("civic_issues.id", ondelete="CASCADE"),
        nullable=False,
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    reviewed_category_id: Mapped[int | None] = mapped_column(
        SmallInteger,
        ForeignKey("issue_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_severity: Mapped[IssueSeverity | None] = mapped_column(
        SAEnum(
            IssueSeverity,
            name="issue_severity",
            values_callable=lambda obj: [item.value for item in obj],
            create_type=False,
        ),
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    prediction: Mapped["IssuePrediction"] = relationship(back_populates="review_logs")
    reviewed_category: Mapped["IssueCategory | None"] = relationship()
    reviewer: Mapped["User"] = relationship()
