"""Civic issue API endpoints (/api/v1/issues)."""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.core.rate_limit import rate_limit_by_user
from app.database.session import get_db
from app.models.enums import IssueSeverity, IssueStatus
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.issue import (
    IssueCreateRequest,
    IssueResponse,
    IssueUpdateRequest,
    NearbyIssueResponse,
)
from app.services import issue_service, ml_service

router = APIRouter(prefix="/issues", tags=["Civic Issues"])

_create_issue_rate_limit = rate_limit_by_user(
    scope="create_issue",
    max_requests_attr="RATE_LIMIT_ISSUE_CREATE_MAX",
    window_seconds_attr="RATE_LIMIT_ISSUE_CREATE_WINDOW_SECONDS",
    user_dependency=get_current_user,
)


@router.post(
    "/",
    response_model=IssueResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a new civic issue",
    dependencies=[Depends(_create_issue_rate_limit)],
)
def create_issue(
    payload: IssueCreateRequest,
    response: Response,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IssueResponse:
    """Create a civic issue (citizen or government official personal report).

    Supports optional `Idempotency-Key` header and queues non-blocking AI prediction.
    """
    issue_response, replayed = issue_service.create_issue(
        db,
        payload=payload,
        current_user=current_user,
        idempotency_key=idempotency_key,
    )
    if replayed:
        response.headers["X-Idempotent-Replay"] = "true"
    else:
        background_tasks.add_task(ml_service.run_prediction_in_background, issue_response.id)
    return issue_response


@router.get(
    "/",
    response_model=PaginatedResponse[IssueResponse],
    summary="List civic issues with pagination and filters",
)
def list_issues(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    category_id: int | None = Query(default=None, ge=1),
    severity: IssueSeverity | None = Query(default=None),
    issue_status: IssueStatus | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[IssueResponse]:
    """List issues accessible to the caller (all for admins, own issues for citizens)."""
    return issue_service.list_issues(
        db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        category_id=category_id,
        severity=severity,
        status=issue_status,
    )


@router.get(
    "/nearby",
    response_model=list[NearbyIssueResponse],
    summary="Find civic issues within a geographic radius (PostGIS)",
)
def list_nearby_issues(
    latitude: float = Query(..., ge=-90.0, le=90.0),
    longitude: float = Query(..., ge=-180.0, le=180.0),
    radius: float = Query(
        default=1000.0,
        gt=0.0,
        le=50000.0,
        description="Search radius in meters (max 50,000 m).",
    ),
    limit: int = Query(default=50, ge=1, le=100),
    category_id: int | None = Query(default=None, ge=1),
    severity: IssueSeverity | None = Query(default=None),
    issue_status: IssueStatus | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NearbyIssueResponse]:
    """Return issues within `radius` meters of `(latitude, longitude)`, nearest first."""
    return issue_service.find_nearby_issues(
        db,
        current_user=current_user,
        latitude=latitude,
        longitude=longitude,
        radius_meters=radius,
        limit=limit,
        category_id=category_id,
        severity=severity,
        status=issue_status,
    )


@router.get(
    "/my",
    response_model=PaginatedResponse[IssueResponse],
    summary="List issues submitted by the logged-in user",
)
def list_my_issues(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    category_id: int | None = Query(default=None, ge=1),
    severity: IssueSeverity | None = Query(default=None),
    issue_status: IssueStatus | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[IssueResponse]:
    """Return paginated civic issues submitted by the authenticated user."""
    return issue_service.list_issues(
        db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        category_id=category_id,
        severity=severity,
        status=issue_status,
        only_mine=True,
    )


@router.get(
    "/{issue_id}",
    response_model=IssueResponse,
    summary="Get civic issue details",
)
def get_issue(
    issue_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IssueResponse:
    """Return a single civic issue and its status history (owner or admin only)."""
    return issue_service.get_issue_by_id(
        db,
        issue_id=issue_id,
        current_user=current_user,
    )


@router.patch(
    "/{issue_id}",
    response_model=IssueResponse,
    summary="Update a civic issue or transition its status",
)
def update_issue(
    issue_id: UUID,
    payload: IssueUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IssueResponse:
    """Allow owner edits while reported, or admin edits and status transitions."""
    return issue_service.update_issue(
        db,
        issue_id=issue_id,
        payload=payload,
        current_user=current_user,
    )
