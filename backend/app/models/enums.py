"""Database and domain enum definitions."""

import enum


class UserRole(str, enum.Enum):
    """Account role controlling portal access and authorization.

    `ADMIN` is retained for backward compatibility with existing Phase 2 accounts
    and is treated equivalently to platform administrator access.
    """

    CITIZEN = "citizen"
    ADMIN = "admin"
    GOVERNMENT_OFFICIAL = "government_official"
    DEPARTMENT_ADMIN = "department_admin"
    AUTHORITY_ADMIN = "authority_admin"
    SUPER_ADMIN = "super_admin"


GOVERNMENT_ROLES: frozenset[UserRole] = frozenset(
    {
        UserRole.GOVERNMENT_OFFICIAL,
        UserRole.DEPARTMENT_ADMIN,
        UserRole.AUTHORITY_ADMIN,
        UserRole.SUPER_ADMIN,
        UserRole.ADMIN,
    }
)

PLATFORM_ADMIN_ROLES: frozenset[UserRole] = frozenset(
    {
        UserRole.SUPER_ADMIN,
        UserRole.ADMIN,
    }
)


class IssueSeverity(str, enum.Enum):
    """Severity level assigned to a reported civic issue."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IssueStatus(str, enum.Enum):
    """Citizen-facing lifecycle status of a civic issue."""

    REPORTED = "reported"
    VERIFIED = "verified"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    REJECTED = "rejected"


class AuthorityType(str, enum.Enum):
    """Configurable local/regional government authority tier."""

    STATE_GOVERNMENT = "state_government"
    DISTRICT_ADMINISTRATION = "district_administration"
    MUNICIPAL_CORPORATION = "municipal_corporation"
    MUNICIPALITY = "municipality"
    NAGAR_PANCHAYAT = "nagar_panchayat"
    GRAM_PANCHAYAT = "gram_panchayat"
    BLOCK_ADMINISTRATION = "block_administration"
    OTHER = "other"


class AssignmentStatus(str, enum.Enum):
    """Routing and assignment lifecycle state (kept separate from issue_status)."""

    UNASSIGNED = "unassigned"
    NEEDS_MANUAL_REVIEW = "needs_manual_review"
    JURISDICTION_IDENTIFIED = "jurisdiction_identified"
    AUTHORITY_ASSIGNED = "authority_assigned"
    DEPARTMENT_ASSIGNED = "department_assigned"
    OFFICIAL_ASSIGNED = "official_assigned"
    REASSIGNED = "reassigned"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    REJECTED = "rejected"


class NotificationType(str, enum.Enum):
    """Supported in-app notification event types."""

    ISSUE_ASSIGNED_AUTHORITY = "issue_assigned_authority"
    ISSUE_ASSIGNED_DEPARTMENT = "issue_assigned_department"
    ISSUE_ASSIGNED_OFFICIAL = "issue_assigned_official"
    ISSUE_REASSIGNED = "issue_reassigned"
    ISSUE_STATUS_CHANGED = "issue_status_changed"
    ISSUE_RESOLVED = "issue_resolved"
    ISSUE_REJECTED = "issue_rejected"
