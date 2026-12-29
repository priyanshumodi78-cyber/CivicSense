"""In-app notification service (no external email/SMS delivery in this phase)."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.enums import NotificationType, UserRole
from app.models.government_official_assignment import GovernmentOfficialAssignment
from app.models.notification import Notification
from app.models.user import User


def create_notification(
    db: Session,
    *,
    recipient_user_id: UUID,
    notification_type: NotificationType,
    title: str,
    message: str,
    issue_id: UUID | None = None,
) -> Notification:
    """Create a notification record within the active caller transaction."""
    notification = Notification(
        recipient_user_id=recipient_user_id,
        issue_id=issue_id,
        notification_type=notification_type,
        title=title,
        message=message,
        is_read=False,
    )
    db.add(notification)
    return notification


def notify_authority_admins(
    db: Session,
    *,
    authority_id: UUID,
    issue_id: UUID,
    notification_type: NotificationType,
    title: str,
    message: str,
    exclude_user_id: UUID | None = None,
) -> list[Notification]:
    """Notify active, verified authority admins belonging to `authority_id`."""
    stmt = (
        select(User.id)
        .join(GovernmentOfficialAssignment, GovernmentOfficialAssignment.user_id == User.id)
        .where(
            GovernmentOfficialAssignment.authority_id == authority_id,
            GovernmentOfficialAssignment.is_active.is_(True),
            GovernmentOfficialAssignment.is_verified.is_(True),
            User.is_active.is_(True),
            User.official_verified.is_(True),
            User.role == UserRole.AUTHORITY_ADMIN,
        )
        .distinct()
    )
    recipient_ids = list(db.scalars(stmt).all())
    created: list[Notification] = []
    for uid in recipient_ids:
        if exclude_user_id and uid == exclude_user_id:
            continue
        created.append(
            create_notification(
                db,
                recipient_user_id=uid,
                issue_id=issue_id,
                notification_type=notification_type,
                title=title,
                message=message,
            )
        )
    return created


def notify_department_admins(
    db: Session,
    *,
    authority_id: UUID,
    department_id: UUID,
    issue_id: UUID,
    notification_type: NotificationType,
    title: str,
    message: str,
    exclude_user_id: UUID | None = None,
) -> list[Notification]:
    """Notify active, verified department admins for `(authority_id, department_id)`."""
    stmt = (
        select(User.id)
        .join(GovernmentOfficialAssignment, GovernmentOfficialAssignment.user_id == User.id)
        .where(
            GovernmentOfficialAssignment.authority_id == authority_id,
            GovernmentOfficialAssignment.department_id == department_id,
            GovernmentOfficialAssignment.is_active.is_(True),
            GovernmentOfficialAssignment.is_verified.is_(True),
            User.is_active.is_(True),
            User.official_verified.is_(True),
            User.role == UserRole.DEPARTMENT_ADMIN,
        )
        .distinct()
    )
    recipient_ids = list(db.scalars(stmt).all())
    created: list[Notification] = []
    for uid in recipient_ids:
        if exclude_user_id and uid == exclude_user_id:
            continue
        created.append(
            create_notification(
                db,
                recipient_user_id=uid,
                issue_id=issue_id,
                notification_type=notification_type,
                title=title,
                message=message,
            )
        )
    return created


def list_user_notifications(
    db: Session,
    *,
    user_id: UUID,
    unread_only: bool = False,
    limit: int = 50,
) -> list[Notification]:
    """List in-app notifications for the given recipient, newest first."""
    stmt = select(Notification).where(Notification.recipient_user_id == user_id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    stmt = stmt.order_by(Notification.created_at.desc()).limit(limit)
    return list(db.scalars(stmt).all())


def mark_notification_read(
    db: Session,
    *,
    notification_id: UUID,
    user_id: UUID,
) -> Notification:
    """Mark a single notification owned by `user_id` as read."""
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.recipient_user_id == user_id,
        )
    )
    if notification is None:
        raise NotFoundError("Notification not found.")
    if not notification.is_read:
        notification.is_read = True
        notification.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notification)
    return notification


def mark_all_notifications_read(db: Session, *, user_id: UUID) -> int:
    """Mark all unread notifications for `user_id` as read; return updated count."""
    now = datetime.now(timezone.utc)
    result = db.execute(
        update(Notification)
        .where(
            Notification.recipient_user_id == user_id,
            Notification.is_read.is_(False),
        )
        .values(is_read=True, read_at=now)
    )
    db.commit()
    return int(result.rowcount or 0)


def count_unread_notifications(db: Session, *, user_id: UUID) -> int:
    """Return unread notification count for `user_id`."""
    return int(
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.recipient_user_id == user_id,
                Notification.is_read.is_(False),
            )
        )
        or 0
    )
