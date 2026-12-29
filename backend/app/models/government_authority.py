"""GovernmentAuthority hierarchical ORM model."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.enums import AuthorityType

if TYPE_CHECKING:
    from app.models.government_department import GovernmentDepartment
    from app.models.jurisdiction import Jurisdiction


class GovernmentAuthority(Base):
    """Configurable government body supporting parent-child hierarchies."""

    __tablename__ = "government_authorities"
    __table_args__ = (
        UniqueConstraint("official_code", name="uq_government_authorities_official_code"),
        Index("idx_gov_authorities_type", "authority_type"),
        Index("idx_gov_authorities_parent_id", "parent_authority_id"),
        Index("idx_gov_authorities_state_district", "state", "district"),
        Index("idx_gov_authorities_is_active", "is_active"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=func.gen_random_uuid(),
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    authority_type: Mapped[AuthorityType] = mapped_column(
        SAEnum(
            AuthorityType,
            name="authority_type",
            values_callable=lambda obj: [item.value for item in obj],
        ),
        nullable=False,
    )
    parent_authority_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("government_authorities.id", ondelete="SET NULL"),
        nullable=True,
    )
    official_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    state: Mapped[str] = mapped_column(String(120), nullable=False)
    district: Mapped[str | None] = mapped_column(String(120), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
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

    parent: Mapped["GovernmentAuthority | None"] = relationship(
        remote_side=[id],
        back_populates="children",
    )
    children: Mapped[list["GovernmentAuthority"]] = relationship(
        back_populates="parent",
    )
    jurisdictions: Mapped[list["Jurisdiction"]] = relationship(
        back_populates="authority",
        cascade="all, delete-orphan",
    )
    departments: Mapped[list["GovernmentDepartment"]] = relationship(
        back_populates="authority",
        cascade="all, delete-orphan",
    )
