"""Export all SQLAlchemy ORM models so Alembic discovers Base.metadata."""

from app.models.category_department_mapping import CategoryDepartmentMapping
from app.models.civic_issue import CivicIssue
from app.models.enums import (
    AssignmentStatus,
    AuthorityType,
    IssueSeverity,
    IssueStatus,
    NotificationType,
    UserRole,
)
from app.models.government_authority import GovernmentAuthority
from app.models.government_department import GovernmentDepartment
from app.models.government_official_assignment import GovernmentOfficialAssignment
from app.models.idempotency_key import IdempotencyKey
from app.models.issue_assignment import IssueAssignment
from app.models.issue_category import IssueCategory
from app.models.issue_prediction import IssuePrediction, PredictionReviewLog
from app.models.issue_status_history import IssueStatusHistory
from app.models.jurisdiction import Jurisdiction
from app.models.notification import Notification
from app.models.refresh_token import RefreshToken
from app.models.uploaded_image import UploadedImage
from app.models.user import User

__all__ = [
    "AssignmentStatus",
    "AuthorityType",
    "CategoryDepartmentMapping",
    "CivicIssue",
    "GovernmentAuthority",
    "GovernmentDepartment",
    "GovernmentOfficialAssignment",
    "IdempotencyKey",
    "IssueAssignment",
    "IssueCategory",
    "IssuePrediction",
    "IssueSeverity",
    "IssueStatus",
    "IssueStatusHistory",
    "Jurisdiction",
    "Notification",
    "NotificationType",
    "PredictionReviewLog",
    "RefreshToken",
    "UploadedImage",
    "User",
    "UserRole",
]
