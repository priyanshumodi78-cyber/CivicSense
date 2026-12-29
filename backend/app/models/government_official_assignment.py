"""GovernmentOfficialAssignment membership ORM model."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base

if TYPE_CHECKING:
    from app.models.government_authority import GovernmentAuthority
    from app.models.government_department import GovernmentDepartment
    from app.models.user import User


class GovernmentOfficialAssignment(Base):
    """Links a government user to an authorized authority and optional department."""

    __tablename__ = "government_official_assignments"
    __table_args__ = (
        Index("idx_gov_official_user_id", "user_id"),
        Index("idx_gov_official_authority_id", "authority_id"),
        Index("idx_gov_official_department_id", "department_id"),
        Index("idx_gov_official_active_verified", "user_id", "is_active", "is_verified"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=func.gen_random_uuid(),
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    authority_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("government_authorities.id", ondelete="CASCADE"),
        nullable=False,
    )
    department_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("government_departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    designation: Mapped[str] = mapped_column(String(120), nullable=False)
    is_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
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

    user: Mapped["User"] = relationship(back_populates="official_assignments")
    authority: Mapped["GovernmentAuthority"] = relationship()
    department: Mapped["GovernmentDepartment | None"] = relationship()
