"""Extend schema for dual portal RBAC, PostGIS jurisdictions, routing, and notifications.

Revision ID: 0002_dual_portal_routing
Revises: 0001_initial_phase2
Create Date: 2026-12-27 13:45:00
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002_dual_portal_routing"
down_revision: str | None = "0001_initial_phase2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

authority_type_enum = postgresql.ENUM(
    "state_government",
    "district_administration",
    "municipal_corporation",
    "municipality",
    "nagar_panchayat",
    "gram_panchayat",
    "block_administration",
    "other",
    name="authority_type",
    create_type=False,
)
assignment_status_enum = postgresql.ENUM(
    "unassigned",
    "needs_manual_review",
    "jurisdiction_identified",
    "authority_assigned",
    "department_assigned",
    "official_assigned",
    "reassigned",
    "in_progress",
    "resolved",
    "rejected",
    name="assignment_status",
    create_type=False,
)
notification_type_enum = postgresql.ENUM(
    "issue_assigned_authority",
    "issue_assigned_department",
    "issue_assigned_official",
    "issue_reassigned",
    "issue_status_changed",
    "issue_resolved",
    "issue_rejected",
    name="notification_type",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()

    # Extend user_role enum safely (keeps existing citizen/admin values intact).
    for role_value in (
        "government_official",
        "department_admin",
        "authority_admin",
        "super_admin",
    ):
        op.execute(f"ALTER TYPE user_role ADD VALUE IF NOT EXISTS '{role_value}';")

    # Create new enums once before referencing them in tables.
    authority_type_enum.create(bind, checkfirst=True)
    assignment_status_enum.create(bind, checkfirst=True)
    notification_type_enum.create(bind, checkfirst=True)

    # Extend users with official identity & verification fields.
    op.add_column("users", sa.Column("employee_id", sa.String(length=64), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "official_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "users",
        sa.Column("official_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_unique_constraint("uq_users_employee_id", "users", ["employee_id"])

    # Extend issue_status_history with internal-note flag for citizen sanitization.
    op.add_column(
        "issue_status_history",
        sa.Column(
            "is_internal",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )

    # Government authorities (configurable hierarchy).
    op.create_table(
        "government_authorities",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("authority_type", authority_type_enum, nullable=False),
        sa.Column(
            "parent_authority_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("government_authorities.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("official_code", sa.String(length=80), nullable=True),
        sa.Column("state", sa.String(length=120), nullable=False),
        sa.Column("district", sa.String(length=120), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("contact_email", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        sa.UniqueConstraint("official_code", name="uq_government_authorities_official_code"),
    )
    op.create_index("idx_gov_authorities_type", "government_authorities", ["authority_type"])
    op.create_index(
        "idx_gov_authorities_parent_id", "government_authorities", ["parent_authority_id"]
    )
    op.create_index(
        "idx_gov_authorities_state_district", "government_authorities", ["state", "district"]
    )
    op.create_index("idx_gov_authorities_is_active", "government_authorities", ["is_active"])

    # PostGIS MULTIPOLYGON jurisdictions with GiST index.
    op.create_table(
        "jurisdictions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "authority_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("government_authorities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "boundary",
            geoalchemy2.types.Geometry(
                geometry_type="MULTIPOLYGON",
                srid=4326,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
            ),
            nullable=False,
        ),
        sa.Column("routing_priority", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
    )
    op.create_index("idx_jurisdictions_authority_id", "jurisdictions", ["authority_id"])
    op.create_index("idx_jurisdictions_is_active", "jurisdictions", ["is_active"])
    op.create_index(
        "idx_jurisdictions_boundary_gist",
        "jurisdictions",
        ["boundary"],
        postgresql_using="gist",
    )

    # Government departments per authority.
    op.create_table(
        "government_departments",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "authority_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("government_authorities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("department_code", sa.String(length=50), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        sa.UniqueConstraint("authority_id", "department_code", name="uq_gov_dept_authority_code"),
        sa.UniqueConstraint("authority_id", "name", name="uq_gov_dept_authority_name"),
    )
    op.create_index(
        "idx_gov_departments_authority_id", "government_departments", ["authority_id"]
    )
    op.create_index("idx_gov_departments_is_active", "government_departments", ["is_active"])

    # Government official memberships (supports multi-authority/department assignments).
    op.create_table(
        "government_official_assignments",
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
        sa.Column(
            "authority_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("government_authorities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "department_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("government_departments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("designation", sa.String(length=120), nullable=False),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
    )
    op.create_index("idx_gov_official_user_id", "government_official_assignments", ["user_id"])
    op.create_index(
        "idx_gov_official_authority_id", "government_official_assignments", ["authority_id"]
    )
    op.create_index(
        "idx_gov_official_department_id", "government_official_assignments", ["department_id"]
    )
    op.create_index(
        "idx_gov_official_active_verified",
        "government_official_assignments",
        ["user_id", "is_active", "is_verified"],
    )

    # Configurable category-to-department mapping per authority.
    op.create_table(
        "category_department_mappings",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "authority_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("government_authorities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "category_id",
            sa.SmallInteger(),
            sa.ForeignKey("issue_categories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "department_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("government_departments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        sa.UniqueConstraint(
            "authority_id",
            "category_id",
            name="uq_cat_dept_mapping_authority_category",
        ),
    )
    op.create_index(
        "idx_cat_dept_mapping_authority_id", "category_department_mappings", ["authority_id"]
    )
    op.create_index(
        "idx_cat_dept_mapping_department_id", "category_department_mappings", ["department_id"]
    )

    # Extend civic_issues with authority-routing columns (all additive & nullable/defaulted).
    op.add_column(
        "civic_issues",
        sa.Column("jurisdiction_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "civic_issues",
        sa.Column("authority_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "civic_issues",
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "civic_issues",
        sa.Column("assigned_official_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "civic_issues",
        sa.Column(
            "assignment_status",
            assignment_status_enum,
            nullable=False,
            server_default="unassigned",
        ),
    )
    op.create_foreign_key(
        "fk_civic_issues_jurisdiction_id",
        "civic_issues",
        "jurisdictions",
        ["jurisdiction_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_civic_issues_authority_id",
        "civic_issues",
        "government_authorities",
        ["authority_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_civic_issues_department_id",
        "civic_issues",
        "government_departments",
        ["department_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_civic_issues_assigned_official_id",
        "civic_issues",
        "users",
        ["assigned_official_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("idx_civic_issues_authority_id", "civic_issues", ["authority_id"])
    op.create_index("idx_civic_issues_department_id", "civic_issues", ["department_id"])
    op.create_index(
        "idx_civic_issues_assigned_official_id", "civic_issues", ["assigned_official_id"]
    )
    op.create_index("idx_civic_issues_assignment_status", "civic_issues", ["assignment_status"])

    # Complaint assignment history table.
    op.create_table(
        "issue_assignments",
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
            "authority_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("government_authorities.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "department_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("government_departments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "assigned_to_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "assigned_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("assignment_status", assignment_status_enum, nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_internal", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("idx_issue_assignments_issue_id", "issue_assignments", ["issue_id"])
    op.create_index("idx_issue_assignments_authority_id", "issue_assignments", ["authority_id"])
    op.create_index("idx_issue_assignments_department_id", "issue_assignments", ["department_id"])
    op.create_index(
        "idx_issue_assignments_assigned_to", "issue_assignments", ["assigned_to_user_id"]
    )
    op.create_index(
        "idx_issue_assignments_issue_current", "issue_assignments", ["issue_id", "is_current"]
    )

    # In-app notifications table.
    op.create_table(
        "notifications",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "recipient_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "issue_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("civic_issues.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("notification_type", notification_type_enum, nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "idx_notifications_recipient_created",
        "notifications",
        ["recipient_user_id", "created_at"],
    )
    op.create_index(
        "idx_notifications_recipient_unread",
        "notifications",
        ["recipient_user_id", "is_read"],
    )
    op.create_index("idx_notifications_issue_id", "notifications", ["issue_id"])


def downgrade() -> None:
    op.drop_index("idx_notifications_issue_id", table_name="notifications")
    op.drop_index("idx_notifications_recipient_unread", table_name="notifications")
    op.drop_index("idx_notifications_recipient_created", table_name="notifications")
    op.drop_table("notifications")

    op.drop_index("idx_issue_assignments_issue_current", table_name="issue_assignments")
    op.drop_index("idx_issue_assignments_assigned_to", table_name="issue_assignments")
    op.drop_index("idx_issue_assignments_department_id", table_name="issue_assignments")
    op.drop_index("idx_issue_assignments_authority_id", table_name="issue_assignments")
    op.drop_index("idx_issue_assignments_issue_id", table_name="issue_assignments")
    op.drop_table("issue_assignments")

    op.drop_index("idx_civic_issues_assignment_status", table_name="civic_issues")
    op.drop_index("idx_civic_issues_assigned_official_id", table_name="civic_issues")
    op.drop_index("idx_civic_issues_department_id", table_name="civic_issues")
    op.drop_index("idx_civic_issues_authority_id", table_name="civic_issues")
    op.drop_constraint("fk_civic_issues_assigned_official_id", "civic_issues", type_="foreignkey")
    op.drop_constraint("fk_civic_issues_department_id", "civic_issues", type_="foreignkey")
    op.drop_constraint("fk_civic_issues_authority_id", "civic_issues", type_="foreignkey")
    op.drop_constraint("fk_civic_issues_jurisdiction_id", "civic_issues", type_="foreignkey")
    op.drop_column("civic_issues", "assignment_status")
    op.drop_column("civic_issues", "assigned_official_id")
    op.drop_column("civic_issues", "department_id")
    op.drop_column("civic_issues", "authority_id")
    op.drop_column("civic_issues", "jurisdiction_id")

    op.drop_index(
        "idx_cat_dept_mapping_department_id", table_name="category_department_mappings"
    )
    op.drop_index("idx_cat_dept_mapping_authority_id", table_name="category_department_mappings")
    op.drop_table("category_department_mappings")

    op.drop_index(
        "idx_gov_official_active_verified", table_name="government_official_assignments"
    )
    op.drop_index("idx_gov_official_department_id", table_name="government_official_assignments")
    op.drop_index("idx_gov_official_authority_id", table_name="government_official_assignments")
    op.drop_index("idx_gov_official_user_id", table_name="government_official_assignments")
    op.drop_table("government_official_assignments")

    op.drop_index("idx_gov_departments_is_active", table_name="government_departments")
    op.drop_index("idx_gov_departments_authority_id", table_name="government_departments")
    op.drop_table("government_departments")

    op.drop_index("idx_jurisdictions_boundary_gist", table_name="jurisdictions")
    op.drop_index("idx_jurisdictions_is_active", table_name="jurisdictions")
    op.drop_index("idx_jurisdictions_authority_id", table_name="jurisdictions")
    op.drop_table("jurisdictions")

    op.drop_index("idx_gov_authorities_is_active", table_name="government_authorities")
    op.drop_index("idx_gov_authorities_state_district", table_name="government_authorities")
    op.drop_index("idx_gov_authorities_parent_id", table_name="government_authorities")
    op.drop_index("idx_gov_authorities_type", table_name="government_authorities")
    op.drop_table("government_authorities")

    op.drop_column("issue_status_history", "is_internal")

    op.drop_constraint("uq_users_employee_id", "users", type_="unique")
    op.drop_column("users", "official_verified_at")
    op.drop_column("users", "official_verified")
    op.drop_column("users", "employee_id")

    bind = op.get_bind()
    notification_type_enum.drop(bind, checkfirst=True)
    assignment_status_enum.drop(bind, checkfirst=True)
    authority_type_enum.drop(bind, checkfirst=True)
    # Note: PostgreSQL does not support dropping individual enum labels from user_role.
