"""Jurisdiction PostGIS MULTIPOLYGON boundary ORM model."""

from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from geoalchemy2 import Geometry
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base

if TYPE_CHECKING:
    from app.models.government_authority import GovernmentAuthority


class Jurisdiction(Base):
    """PostGIS geographic boundary owned by a GovernmentAuthority."""

    __tablename__ = "jurisdictions"
    __table_args__ = (
        Index("idx_jurisdictions_authority_id", "authority_id"),
        Index("idx_jurisdictions_is_active", "is_active"),
        Index("idx_jurisdictions_boundary_gist", "boundary", postgresql_using="gist"),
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
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # spatial_index=False because idx_jurisdictions_boundary_gist is explicitly declared above.
    boundary: Mapped[Any] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False),
        nullable=False,
    )
    # Explicit routing tie-breaker when jurisdiction polygons overlap (higher wins).
    routing_priority: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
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

    authority: Mapped["GovernmentAuthority"] = relationship(back_populates="jurisdictions")
