"""IssueAssignment routing and assignment history ORM model."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, ForeignKey, Index, Text, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.enums import AssignmentStatus

if TYPE_CHECKING:
    from app.models.civic_issue import CivicIssue
    from app.models.government_authority import GovernmentAuthority
    from app.models.government_department import GovernmentDepartment
    from app.models.user import User


class IssueAssignment(Base):
    """Tracks every authority, department, and official assignment for an issue."""

    __tablename__ = "issue_assignments"
    __table_args__ = (
        Index("idx_issue_assignments_issue_id", "issue_id"),
        Index("idx_issue_assignments_authority_id", "authority_id"),
        Index("idx_issue_assignments_department_id", "department_id"),
        Index("idx_issue_assignments_assigned_to", "assigned_to_user_id"),
        Index("idx_issue_assignments_issue_current", "issue_id", "is_current"),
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
    authority_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("government_authorities.id", ondelete="RESTRICT"),
        nullable=False,
    )
    department_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("government_departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_to_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    assignment_status: Mapped[AssignmentStatus] = mapped_column(
        SAEnum(
            AssignmentStatus,
            name="assignment_status",
            values_callable=lambda obj: [item.value for item in obj],
            create_type=False,
        ),
        nullable=False,
    )
    is_current: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )
    is_internal: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    issue: Mapped["CivicIssue"] = relationship(back_populates="assignments")
    authority: Mapped["GovernmentAuthority"] = relationship()
    department: Mapped["GovernmentDepartment | None"] = relationship()
    assigned_to_user: Mapped["User | None"] = relationship(foreign_keys=[assigned_to_user_id])
    assigned_by_user: Mapped["User | None"] = relationship(foreign_keys=[assigned_by_user_id])
