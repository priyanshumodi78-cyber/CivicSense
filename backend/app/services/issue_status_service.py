"""Service enforcing civic issue status transition rules and audit history."""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, BadRequestError
from app.models.civic_issue import CivicIssue
from app.models.enums import (
    GOVERNMENT_ROLES,
    AssignmentStatus,
    IssueStatus,
    NotificationType,
)
from app.models.issue_status_history import IssueStatusHistory
from app.models.user import User
from app.services.notification_service import create_notification

ALLOWED_TRANSITIONS: dict[IssueStatus, frozenset[IssueStatus]] = {
    IssueStatus.REPORTED: frozenset({IssueStatus.VERIFIED, IssueStatus.REJECTED}),
    IssueStatus.VERIFIED: frozenset({IssueStatus.IN_PROGRESS, IssueStatus.REJECTED}),
    IssueStatus.IN_PROGRESS: frozenset({IssueStatus.RESOLVED, IssueStatus.REJECTED}),
    IssueStatus.RESOLVED: frozenset({IssueStatus.IN_PROGRESS}),
    IssueStatus.REJECTED: frozenset(),
}


def record_initial_status(
    db: Session,
    *,
    issue: CivicIssue,
    actor: User,
    remarks: str | None = "Issue reported by citizen.",
) -> IssueStatusHistory:
    """Append the initial reported history entry within the active transaction."""
    history = IssueStatusHistory(
        issue=issue,
        old_status=None,
        new_status=IssueStatus.REPORTED,
        changed_by=actor.id,
        remarks=remarks,
        is_internal=False,
    )
    db.add(history)
    return history


def transition_issue_status(
    db: Session,
    *,
    issue: CivicIssue,
    new_status: IssueStatus,
    actor: User,
    remarks: str | None = None,
    is_internal: bool = False,
) -> IssueStatusHistory:
    """Validate and apply an authorized issue status transition.

    Caller must have already verified authority/department scoping.
    Does not commit; caller owns the transaction for atomicity.
    """
    if actor.role not in GOVERNMENT_ROLES:
        raise AuthorizationError("Only authorized officials can change civic issue status.")

    old_status = issue.status
    if new_status == old_status:
        raise BadRequestError(f"Issue is already in '{old_status.value}' status.")

    allowed = ALLOWED_TRANSITIONS.get(old_status, frozenset())
    if new_status not in allowed:
        allowed_labels = ", ".join(sorted(s.value for s in allowed)) or "none (terminal state)"
        raise BadRequestError(
            f"Invalid status transition from '{old_status.value}' to '{new_status.value}'. "
            f"Allowed next statuses: {allowed_labels}."
        )

    issue.status = new_status
    if new_status == IssueStatus.RESOLVED:
        issue.resolved_at = datetime.now(timezone.utc)
        issue.assignment_status = AssignmentStatus.RESOLVED
    elif new_status == IssueStatus.REJECTED:
        issue.assignment_status = AssignmentStatus.REJECTED
    elif new_status == IssueStatus.IN_PROGRESS:
        if old_status == IssueStatus.RESOLVED:
            issue.resolved_at = None
        issue.assignment_status = AssignmentStatus.IN_PROGRESS

    history = IssueStatusHistory(
        issue_id=issue.id,
        old_status=old_status,
        new_status=new_status,
        changed_by=actor.id,
        remarks=remarks,
        is_internal=is_internal,
    )
    db.add(history)

    # Notify citizen on status change (never leak internal remarks).
    if new_status == IssueStatus.RESOLVED:
        n_type = NotificationType.ISSUE_RESOLVED
        title = "Your civic issue has been resolved"
    elif new_status == IssueStatus.REJECTED:
        n_type = NotificationType.ISSUE_REJECTED
        title = "Your civic issue was rejected"
    else:
        n_type = NotificationType.ISSUE_STATUS_CHANGED
        title = f"Issue status updated to {new_status.value}"

    message = f"Issue '{issue.title}' moved from '{old_status.value}' to '{new_status.value}'."
    if remarks and not is_internal:
        message = f"{message} Note: {remarks}"

    create_notification(
        db,
        recipient_user_id=issue.citizen_id,
        issue_id=issue.id,
        notification_type=n_type,
        title=title,
        message=message,
    )
    return history
