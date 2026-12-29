"""IssueStatusHistory append-only audit ORM model."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.enums import IssueStatus

if TYPE_CHECKING:
    from app.models.civic_issue import CivicIssue
    from app.models.user import User


class IssueStatusHistory(Base):
    """Immutable audit record of every civic issue status transition."""

    __tablename__ = "issue_status_history"
    __table_args__ = (
        CheckConstraint(
            "old_status IS NULL OR old_status <> new_status",
            name="chk_issue_status_history_change",
        ),
        Index("idx_issue_status_history_issue_created", "issue_id", "created_at"),
        Index("idx_issue_status_history_changed_by", "changed_by"),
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
    old_status: Mapped[IssueStatus | None] = mapped_column(
        SAEnum(
            IssueStatus,
            name="issue_status",
            values_callable=lambda obj: [item.value for item in obj],
            create_type=False,
        ),
        nullable=True,
    )
    new_status: Mapped[IssueStatus] = mapped_column(
        SAEnum(
            IssueStatus,
            name="issue_status",
            values_callable=lambda obj: [item.value for item in obj],
            create_type=False,
        ),
        nullable=False,
    )
    changed_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_internal: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    issue: Mapped["CivicIssue"] = relationship(back_populates="status_history")
    changed_by_user: Mapped["User"] = relationship(
        back_populates="status_changes",
        foreign_keys=[changed_by],
    )
