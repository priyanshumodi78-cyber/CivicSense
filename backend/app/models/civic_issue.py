"""CivicIssue ORM model with PostGIS GEOGRAPHY(POINT, 4326) spatial column."""

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from geoalchemy2 import Geography
from sqlalchemy import (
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
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.enums import AssignmentStatus, IssueSeverity, IssueStatus

if TYPE_CHECKING:
    from app.models.government_authority import GovernmentAuthority
    from app.models.government_department import GovernmentDepartment
    from app.models.issue_assignment import IssueAssignment
    from app.models.issue_category import IssueCategory
    from app.models.issue_status_history import IssueStatusHistory
    from app.models.jurisdiction import Jurisdiction
    from app.models.user import User


class CivicIssue(Base):
    """Citizen-reported civic issue with PostGIS geographic point location."""

    __tablename__ = "civic_issues"
    __table_args__ = (
        CheckConstraint(
            "ai_confidence IS NULL OR (ai_confidence >= 0 AND ai_confidence <= 1)",
            name="chk_civic_issues_ai_confidence",
        ),
        CheckConstraint(
            "(status = 'resolved' AND resolved_at IS NOT NULL) OR (status <> 'resolved')",
            name="chk_civic_issues_resolved_at",
        ),
        Index("idx_civic_issues_citizen_id", "citizen_id"),
        Index("idx_civic_issues_category_id", "category_id"),
        Index("idx_civic_issues_severity", "severity"),
        Index("idx_civic_issues_status", "status"),
        Index("idx_civic_issues_created_at", "created_at"),
        Index("idx_civic_issues_authority_id", "authority_id"),
        Index("idx_civic_issues_department_id", "department_id"),
        Index("idx_civic_issues_assigned_official_id", "assigned_official_id"),
        Index("idx_civic_issues_assignment_status", "assignment_status"),
        Index("idx_civic_issues_location_gist", "location", postgresql_using="gist"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=func.gen_random_uuid(),
    )
    citizen_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    category_id: Mapped[int] = mapped_column(
        SmallInteger,
        ForeignKey("issue_categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    # spatial_index=False because idx_civic_issues_location_gist is declared explicitly above.
    location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False),
        nullable=False,
    )
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[IssueSeverity] = mapped_column(
        SAEnum(
            IssueSeverity,
            name="issue_severity",
            values_callable=lambda obj: [item.value for item in obj],
        ),
        nullable=False,
        default=IssueSeverity.MEDIUM,
        server_default=IssueSeverity.MEDIUM.value,
    )
    status: Mapped[IssueStatus] = mapped_column(
        SAEnum(
            IssueStatus,
            name="issue_status",
            values_callable=lambda obj: [item.value for item in obj],
        ),
        nullable=False,
        default=IssueStatus.REPORTED,
        server_default=IssueStatus.REPORTED.value,
    )
    ai_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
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
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    # Dual-portal authority routing fields (nullable until routed or manually assigned)
    jurisdiction_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("jurisdictions.id", ondelete="SET NULL"),
        nullable=True,
    )
    authority_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("government_authorities.id", ondelete="SET NULL"),
        nullable=True,
    )
    department_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("government_departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_official_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    assignment_status: Mapped[AssignmentStatus] = mapped_column(
        SAEnum(
            AssignmentStatus,
            name="assignment_status",
            values_callable=lambda obj: [item.value for item in obj],
        ),
        nullable=False,
        default=AssignmentStatus.UNASSIGNED,
        server_default=AssignmentStatus.UNASSIGNED.value,
    )

    citizen: Mapped["User"] = relationship(
        back_populates="issues",
        foreign_keys=[citizen_id],
    )
    assigned_official: Mapped["User | None"] = relationship(
        foreign_keys=[assigned_official_id],
    )
    jurisdiction: Mapped["Jurisdiction | None"] = relationship()
    authority: Mapped["GovernmentAuthority | None"] = relationship()
    department: Mapped["GovernmentDepartment | None"] = relationship()
    category: Mapped["IssueCategory"] = relationship(back_populates="issues")
    status_history: Mapped[list["IssueStatusHistory"]] = relationship(
        back_populates="issue",
        cascade="all, delete-orphan",
        order_by="IssueStatusHistory.created_at",
    )
    assignments: Mapped[list["IssueAssignment"]] = relationship(
        back_populates="issue",
        cascade="all, delete-orphan",
        order_by="IssueAssignment.assigned_at",
    )
