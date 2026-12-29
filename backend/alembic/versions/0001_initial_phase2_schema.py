"""Initial Phase 2 schema with PostGIS, core tables, and seeded categories.

Revision ID: 0001_initial_phase2
Revises:
Create Date: 2026-12-27 13:30:00
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_initial_phase2"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

user_role_enum = postgresql.ENUM(
    "citizen",
    "admin",
    name="user_role",
    create_type=False,
)
issue_severity_enum = postgresql.ENUM(
    "low",
    "medium",
    "high",
    "critical",
    name="issue_severity",
    create_type=False,
)
issue_status_enum = postgresql.ENUM(
    "reported",
    "verified",
    "in_progress",
    "resolved",
    "rejected",
    name="issue_status",
    create_type=False,
)

SEED_CATEGORIES = [
    ("Pothole", "Road surface cavity or depression posing a hazard to vehicles or pedestrians."),
    ("Garbage", "Uncollected waste, littering, or illegal garbage accumulation."),
    ("Broken Streetlight", "Non-functioning, flickering, or damaged public street lighting."),
    ("Water Leakage", "Leaking water supply pipe, valve, or public water main."),
    ("Damaged Road", "Cracked, eroded, washed-out, or structurally damaged road surface."),
    ("Drainage Problem", "Blocked storm drain, overflowing sewer, or waterlogging."),
    ("Other", "Other civic infrastructure or municipal maintenance issue."),
]


def upgrade() -> None:
    # Ensure required extensions exist before creating UUID defaults or PostGIS columns.
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis;")

    bind = op.get_bind()
    user_role_enum.create(bind, checkfirst=True)
    issue_severity_enum.create(bind, checkfirst=True)
    issue_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "users",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.Text(), nullable=False),
        sa.Column("phone_number", sa.String(length=20), nullable=True),
        sa.Column("role", user_role_enum, nullable=False, server_default="citizen"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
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
        sa.CheckConstraint("email = LOWER(email)", name="chk_users_email_lowercase"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("idx_users_role", "users", ["role"], unique=False)
    op.create_index("idx_users_is_active", "users", ["is_active"], unique=False)

    op.create_table(
        "issue_categories",
        sa.Column("id", sa.SmallInteger(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("name", name="uq_issue_categories_name"),
    )

    op.create_table(
        "civic_issues",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "citizen_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "category_id",
            sa.SmallInteger(),
            sa.ForeignKey("issue_categories.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column(
            "location",
            geoalchemy2.types.Geography(
                geometry_type="POINT",
                srid=4326,
                spatial_index=False,
                from_text="ST_GeogFromText",
                name="geography",
            ),
            nullable=False,
        ),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("severity", issue_severity_enum, nullable=False, server_default="medium"),
        sa.Column("status", issue_status_enum, nullable=False, server_default="reported"),
        sa.Column("ai_confidence", sa.Numeric(precision=5, scale=4), nullable=True),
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
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "ai_confidence IS NULL OR (ai_confidence >= 0 AND ai_confidence <= 1)",
            name="chk_civic_issues_ai_confidence",
        ),
        sa.CheckConstraint(
            "(status = 'resolved' AND resolved_at IS NOT NULL) OR (status <> 'resolved')",
            name="chk_civic_issues_resolved_at",
        ),
    )
    op.create_index("idx_civic_issues_citizen_id", "civic_issues", ["citizen_id"], unique=False)
    op.create_index("idx_civic_issues_category_id", "civic_issues", ["category_id"], unique=False)
    op.create_index("idx_civic_issues_severity", "civic_issues", ["severity"], unique=False)
    op.create_index("idx_civic_issues_status", "civic_issues", ["status"], unique=False)
    op.create_index("idx_civic_issues_created_at", "civic_issues", ["created_at"], unique=False)
    op.create_index(
        "idx_civic_issues_location_gist",
        "civic_issues",
        ["location"],
        unique=False,
        postgresql_using="gist",
    )

    op.create_table(
        "issue_status_history",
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
        sa.Column("old_status", issue_status_enum, nullable=True),
        sa.Column("new_status", issue_status_enum, nullable=False),
        sa.Column(
            "changed_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "old_status IS NULL OR old_status <> new_status",
            name="chk_issue_status_history_change",
        ),
    )
    op.create_index(
        "idx_issue_status_history_issue_created",
        "issue_status_history",
        ["issue_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "idx_issue_status_history_changed_by",
        "issue_status_history",
        ["changed_by"],
        unique=False,
    )

    op.create_table(
        "refresh_tokens",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
    )
    op.create_index("ix_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"], unique=True)
    op.create_index("idx_refresh_tokens_user_id", "refresh_tokens", ["user_id"], unique=False)
    op.create_index("idx_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"], unique=False)

    # Idempotently seed the 7 predefined civic issue categories.
    seed_stmt = sa.text(
        """
        INSERT INTO issue_categories (name, description, is_active)
        VALUES (:name, :description, TRUE)
        ON CONFLICT (name) DO NOTHING
        """
    )
    for name, description in SEED_CATEGORIES:
        op.execute(seed_stmt.bindparams(name=name, description=description))


def downgrade() -> None:
    op.drop_index("idx_refresh_tokens_expires_at", table_name="refresh_tokens")
    op.drop_index("idx_refresh_tokens_user_id", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_token_hash", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")

    op.drop_index("idx_issue_status_history_changed_by", table_name="issue_status_history")
    op.drop_index("idx_issue_status_history_issue_created", table_name="issue_status_history")
    op.drop_table("issue_status_history")

    op.drop_index("idx_civic_issues_location_gist", table_name="civic_issues")
    op.drop_index("idx_civic_issues_created_at", table_name="civic_issues")
    op.drop_index("idx_civic_issues_status", table_name="civic_issues")
    op.drop_index("idx_civic_issues_severity", table_name="civic_issues")
    op.drop_index("idx_civic_issues_category_id", table_name="civic_issues")
    op.drop_index("idx_civic_issues_citizen_id", table_name="civic_issues")
    op.drop_table("civic_issues")

    op.drop_table("issue_categories")

    op.drop_index("idx_users_is_active", table_name="users")
    op.drop_index("idx_users_role", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")

    bind = op.get_bind()
    issue_status_enum.drop(bind, checkfirst=True)
    issue_severity_enum.drop(bind, checkfirst=True)
    user_role_enum.drop(bind, checkfirst=True)
