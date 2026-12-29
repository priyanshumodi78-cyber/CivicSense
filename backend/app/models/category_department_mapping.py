"""Configurable category-to-department mapping per government authority."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, SmallInteger, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base

if TYPE_CHECKING:
    from app.models.government_authority import GovernmentAuthority
    from app.models.government_department import GovernmentDepartment
    from app.models.issue_category import IssueCategory


class CategoryDepartmentMapping(Base):
    """Maps an IssueCategory to a responsible department for a given authority."""

    __tablename__ = "category_department_mappings"
    __table_args__ = (
        UniqueConstraint(
            "authority_id",
            "category_id",
            name="uq_cat_dept_mapping_authority_category",
        ),
        Index("idx_cat_dept_mapping_authority_id", "authority_id"),
        Index("idx_cat_dept_mapping_department_id", "department_id"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=func.gen_random_uuid(),
    )
    authority_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("government_authorities.id", ondelete="CASCADE"),
        nullable=False,
    )
    category_id: Mapped[int] = mapped_column(
        SmallInteger,
        ForeignKey("issue_categories.id", ondelete="CASCADE"),
        nullable=False,
    )
    department_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("government_departments.id", ondelete="CASCADE"),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )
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

    authority: Mapped["GovernmentAuthority"] = relationship()
    category: Mapped["IssueCategory"] = relationship()
    department: Mapped["GovernmentDepartment"] = relationship()
