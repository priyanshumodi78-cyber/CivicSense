"""In-app notification endpoints (/api/v1/notifications)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.core.rate_limit import rate_limit_by_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.notification import MarkAllReadResponse, NotificationResponse
from app.services import notification_service

router = APIRouter(prefix="/notifications", tags=["Notifications"])

_notification_mutation_rate_limit = rate_limit_by_user(
    scope="notification_mutation",
    max_requests_attr="RATE_LIMIT_NOTIFICATION_MUTATION_MAX",
    window_seconds_attr="RATE_LIMIT_NOTIFICATION_MUTATION_WINDOW_SECONDS",
    user_dependency=get_current_user,
)


@router.get("", response_model=list[NotificationResponse])
def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationResponse]:
    """Return in-app notifications for the authenticated user, newest first."""
    items = notification_service.list_user_notifications(
        db,
        user_id=current_user.id,
        unread_only=unread_only,
        limit=limit,
    )
    return [NotificationResponse.model_validate(item) for item in items]


@router.patch(
    "/read-all",
    response_model=MarkAllReadResponse,
    dependencies=[Depends(_notification_mutation_rate_limit)],
)
def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MarkAllReadResponse:
    """Mark all unread notifications for the authenticated user as read."""
    count = notification_service.mark_all_notifications_read(db, user_id=current_user.id)
    return MarkAllReadResponse(updated_count=count)


@router.patch(
    "/{notification_id}/read",
    response_model=NotificationResponse,
    dependencies=[Depends(_notification_mutation_rate_limit)],
)
def mark_read(
    notification_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    """Mark a single notification owned by the authenticated user as read."""
    notification = notification_service.mark_notification_read(
        db,
        notification_id=notification_id,
        user_id=current_user.id,
    )
    return NotificationResponse.model_validate(notification)
