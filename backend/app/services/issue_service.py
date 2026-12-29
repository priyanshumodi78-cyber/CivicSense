"""Business logic, PostGIS spatial queries, and authority-scoped RBAC for civic issues."""

import math
from uuid import UUID

from geoalchemy2 import Geography, Geometry
from sqlalchemy import and_, cast, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.api.v1.deps import (
    get_active_memberships,
    has_department_scope,
    is_platform_admin,
)
from app.core.exceptions import AuthorizationError, BadRequestError, ConflictError, NotFoundError
from app.models.civic_issue import CivicIssue
from app.models.enums import (
    GOVERNMENT_ROLES,
    IssueSeverity,
    IssueStatus,
    UserRole,
)
from app.models.issue_category import IssueCategory
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.issue import (
    AssignedAuthoritySummary,
    AssignedDepartmentSummary,
    IssueCreateRequest,
    IssueResponse,
    IssueStatusHistoryResponse,
    IssueUpdateRequest,
    NearbyIssueResponse,
)
from app.services.idempotency_service import (
    compute_request_hash,
    lookup_existing_idempotency_response,
    normalize_idempotency_key,
    store_idempotency_record,
)
from app.services.issue_status_service import record_initial_status, transition_issue_status
from app.services.routing_service import auto_route_issue

_GEOGRAPHY_POINT = Geography(geometry_type="POINT", srid=4326)
_GEOM_EXPR = cast(CivicIssue.location, Geometry(geometry_type="POINT", srid=4326))


def _make_point_geography(longitude: float, latitude: float):
    """Build a PostGIS GEOGRAPHY(POINT, 4326) SQL expression (lon, lat order)."""
    return cast(func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), 4326), _GEOGRAPHY_POINT)


def _has_duty_scope(db: Session, issue: CivicIssue, user: User) -> bool:
    """Return True only when user has official duty authority over `issue`."""
    if is_platform_admin(user):
        return True
    return (
        user.role in GOVERNMENT_ROLES
        and issue.authority_id is not None
        and has_department_scope(db, user, issue.authority_id, issue.department_id)
    )


def _serialize_issue(
    db: Session,
    issue: CivicIssue,
    *,
    latitude: float,
    longitude: float,
    viewer: User,
    category_name: str | None = None,
) -> IssueResponse:
    # Show internal notes ONLY when viewer holds verified government duty scope over this issue
    # (never merely because a user with a government role is viewing their own personal complaint).
    can_view_internal = _has_duty_scope(db, issue, viewer)
    history_entries = [
        IssueStatusHistoryResponse.model_validate(entry)
        for entry in issue.status_history
        if can_view_internal or not entry.is_internal
    ]

    authority_summary = (
        AssignedAuthoritySummary(
            id=issue.authority.id,
            name=issue.authority.name,
            authority_type=issue.authority.authority_type.value,
            state=issue.authority.state,
            district=issue.authority.district,
        )
        if issue.authority is not None
        else None
    )
    department_summary = (
        AssignedDepartmentSummary(
            id=issue.department.id,
            name=issue.department.name,
            department_code=issue.department.department_code,
        )
        if issue.department is not None
        else None
    )

    return IssueResponse(
        id=issue.id,
        citizen_id=issue.citizen_id,
        category_id=issue.category_id,
        category_name=category_name or (issue.category.name if issue.category else None),
        title=issue.title,
        description=issue.description,
        image_url=issue.image_url,
        latitude=float(latitude),
        longitude=float(longitude),
        address=issue.address,
        severity=issue.severity,
        status=issue.status,
        assignment_status=issue.assignment_status,
        assigned_authority=authority_summary,
        assigned_department=department_summary,
        ai_confidence=issue.ai_confidence,
        created_at=issue.created_at,
        updated_at=issue.updated_at,
        resolved_at=issue.resolved_at,
        status_history=history_entries,
    )


def _ensure_active_category(db: Session, category_id: int) -> IssueCategory:
    category = db.get(IssueCategory, category_id)
    if category is None or not category.is_active:
        raise BadRequestError("Selected issue category does not exist or is inactive.")
    return category


def _fetch_issue_row(db: Session, issue_id: UUID):
    stmt = (
        select(
            CivicIssue,
            func.ST_Y(_GEOM_EXPR).label("latitude"),
            func.ST_X(_GEOM_EXPR).label("longitude"),
            IssueCategory.name.label("category_name"),
        )
        .join(IssueCategory, CivicIssue.category_id == IssueCategory.id)
        .options(
            selectinload(CivicIssue.status_history),
            selectinload(CivicIssue.authority),
            selectinload(CivicIssue.department),
        )
        .where(CivicIssue.id == issue_id)
    )
    return db.execute(stmt).first()


def _build_scope_filter(db: Session, user: User, *, only_mine: bool = False):
    """Return a SQLAlchemy filter expression enforcing citizen or authority/dept scope."""
    if only_mine or user.role == UserRole.CITIZEN:
        return CivicIssue.citizen_id == user.id
    if is_platform_admin(user):
        return None
    if not user.official_verified:
        return CivicIssue.id.is_(None)  # always false

    memberships = get_active_memberships(db, user.id)
    if not memberships:
        return CivicIssue.id.is_(None)

    clauses = []
    for m in memberships:
        if user.role == UserRole.AUTHORITY_ADMIN or m.department_id is None:
            clauses.append(CivicIssue.authority_id == m.authority_id)
        else:
            clauses.append(
                and_(
                    CivicIssue.authority_id == m.authority_id,
                    CivicIssue.department_id == m.department_id,
                )
            )
    return or_(*clauses)


def _assert_can_access_issue(db: Session, issue: CivicIssue, user: User) -> None:
    if is_platform_admin(user):
        return
    if issue.citizen_id == user.id:
        return
    if (
        user.role in GOVERNMENT_ROLES
        and issue.authority_id is not None
        and has_department_scope(db, user, issue.authority_id, issue.department_id)
    ):
        return
    raise AuthorizationError("You do not have permission to access this issue.")


def create_issue(
    db: Session,
    *,
    payload: IssueCreateRequest,
    current_user: User,
    idempotency_key: str | None = None,
) -> tuple[IssueResponse, bool]:
    """Create a civic issue, auto-route via PostGIS ST_Covers, and record history atomically.

    Supports optional `Idempotency-Key` protection. Returns `(response, replayed)`.
    """
    normalized_key = normalize_idempotency_key(idempotency_key)
    request_hash: str | None = None
    if normalized_key is not None:
        request_hash = compute_request_hash(payload.model_dump())
        cached = lookup_existing_idempotency_response(
            db,
            user_id=current_user.id,
            key=normalized_key,
            request_hash=request_hash,
        )
        if cached is not None:
            return IssueResponse.model_validate(cached), True

    category = _ensure_active_category(db, payload.category_id)

    issue = CivicIssue(
        citizen_id=current_user.id,
        category_id=category.id,
        title=payload.title,
        description=payload.description,
        image_url=payload.image_url,
        location=_make_point_geography(payload.longitude, payload.latitude),
        address=payload.address,
        severity=payload.severity,
        status=IssueStatus.REPORTED,
    )
    db.add(issue)
    db.flush()  # Obtain issue.id for assignment/history foreign keys.

    record_initial_status(db, issue=issue, actor=current_user)
    auto_route_issue(
        db,
        issue=issue,
        latitude=payload.latitude,
        longitude=payload.longitude,
        actor=current_user,
    )
    db.flush()  # Populate server defaults (id, created_at) on history & routing rows before serializing.

    row = _fetch_issue_row(db, issue.id)
    if row is None:
        raise NotFoundError("Civic issue could not be loaded after creation.")
    persisted, lat, lon, category_name = row
    response_obj = _serialize_issue(
        db,
        persisted,
        latitude=lat,
        longitude=lon,
        viewer=current_user,
        category_name=category_name,
    )

    if normalized_key is not None and request_hash is not None:
        store_idempotency_record(
            db,
            user_id=current_user.id,
            key=normalized_key,
            request_hash=request_hash,
            issue_id=issue.id,
            status_code=201,
            response_json=response_obj.model_dump(mode="json"),
        )

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if normalized_key is not None and request_hash is not None:
            cached = lookup_existing_idempotency_response(
                db,
                user_id=current_user.id,
                key=normalized_key,
                request_hash=request_hash,
            )
            if cached is not None:
                return IssueResponse.model_validate(cached), True
        raise ConflictError("Duplicate or conflicting issue submission.") from exc

    return response_obj, False


def list_issues(
    db: Session,
    *,
    current_user: User,
    page: int = 1,
    page_size: int = 20,
    category_id: int | None = None,
    severity: IssueSeverity | None = None,
    status: IssueStatus | None = None,
    only_mine: bool = False,
) -> PaginatedResponse[IssueResponse]:
    """Return paginated civic issues with filtering and strict RBAC/authority scoping."""
    filters = []
    scope_filter = _build_scope_filter(db, current_user, only_mine=only_mine)
    if scope_filter is not None:
        filters.append(scope_filter)
    if category_id is not None:
        filters.append(CivicIssue.category_id == category_id)
    if severity is not None:
        filters.append(CivicIssue.severity == severity)
    if status is not None:
        filters.append(CivicIssue.status == status)

    total = db.scalar(select(func.count(CivicIssue.id)).where(*filters)) or 0
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    offset = (page - 1) * page_size

    stmt = (
        select(
            CivicIssue,
            func.ST_Y(_GEOM_EXPR).label("latitude"),
            func.ST_X(_GEOM_EXPR).label("longitude"),
            IssueCategory.name.label("category_name"),
        )
        .join(IssueCategory, CivicIssue.category_id == IssueCategory.id)
        .options(
            selectinload(CivicIssue.status_history),
            selectinload(CivicIssue.authority),
            selectinload(CivicIssue.department),
        )
        .where(*filters)
        .order_by(CivicIssue.created_at.desc(), CivicIssue.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    rows = db.execute(stmt).all()
    items = [
        _serialize_issue(
            db,
            issue,
            latitude=lat,
            longitude=lon,
            viewer=current_user,
            category_name=cat_name,
        )
        for issue, lat, lon, cat_name in rows
    ]
    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_issue_by_id(
    db: Session,
    *,
    issue_id: UUID,
    current_user: User,
) -> IssueResponse:
    """Return details for a single civic issue after enforcing permissions."""
    row = _fetch_issue_row(db, issue_id)
    if row is None:
        raise NotFoundError("Civic issue not found.")
    issue, lat, lon, category_name = row
    _assert_can_access_issue(db, issue, current_user)
    return _serialize_issue(
        db,
        issue,
        latitude=lat,
        longitude=lon,
        viewer=current_user,
        category_name=category_name,
    )


def update_issue(
    db: Session,
    *,
    issue_id: UUID,
    payload: IssueUpdateRequest,
    current_user: User,
) -> IssueResponse:
    """Update civic issue metadata and/or transition status atomically."""
    issue = db.get(CivicIssue, issue_id)
    if issue is None:
        raise NotFoundError("Civic issue not found.")

    _assert_can_access_issue(db, issue, current_user)

    update_data = payload.model_dump(exclude_unset=True)
    requested_status = update_data.pop("status", None)
    remarks = update_data.pop("remarks", None)
    is_internal = bool(update_data.pop("is_internal", False))

    has_duty = _has_duty_scope(db, issue, current_user)
    if not has_duty:
        # Personal complaint rules (applies to citizens AND officials without duty scope over this issue).
        if requested_status is not None or is_internal:
            raise AuthorizationError("Only authorized officials can change civic issue status.")
        if update_data and issue.status != IssueStatus.REPORTED:
            raise AuthorizationError(
                "You can only edit personal complaints while they remain in 'reported' status."
            )

    if "category_id" in update_data and update_data["category_id"] is not None:
        _ensure_active_category(db, update_data["category_id"])

    for field, value in update_data.items():
        setattr(issue, field, value)

    if requested_status is not None:
        transition_issue_status(
            db,
            issue=issue,
            new_status=requested_status,
            actor=current_user,
            remarks=remarks,
            is_internal=is_internal,
        )

    db.commit()
    row = _fetch_issue_row(db, issue.id)
    if row is None:
        raise NotFoundError("Civic issue not found.")
    persisted, lat, lon, category_name = row
    return _serialize_issue(
        db,
        persisted,
        latitude=lat,
        longitude=lon,
        viewer=current_user,
        category_name=category_name,
    )


def find_nearby_issues(
    db: Session,
    *,
    current_user: User,
    latitude: float,
    longitude: float,
    radius_meters: float,
    limit: int = 50,
    category_id: int | None = None,
    severity: IssueSeverity | None = None,
    status: IssueStatus | None = None,
) -> list[NearbyIssueResponse]:
    """Query civic issues within radius_meters using PostGIS ST_DWithin & ST_Distance."""
    origin = _make_point_geography(longitude, latitude)
    distance_expr = func.ST_Distance(CivicIssue.location, origin).label("distance_meters")

    filters: list[ColumnElement[bool]] = [
        func.ST_DWithin(CivicIssue.location, origin, radius_meters)
    ]
    scope_filter = _build_scope_filter(db, current_user)
    if scope_filter is not None:
        filters.append(scope_filter)
    if category_id is not None:
        filters.append(CivicIssue.category_id == category_id)
    if severity is not None:
        filters.append(CivicIssue.severity == severity)
    if status is not None:
        filters.append(CivicIssue.status == status)

    stmt = (
        select(
            CivicIssue,
            func.ST_Y(_GEOM_EXPR).label("latitude"),
            func.ST_X(_GEOM_EXPR).label("longitude"),
            IssueCategory.name.label("category_name"),
            distance_expr,
        )
        .join(IssueCategory, CivicIssue.category_id == IssueCategory.id)
        .options(
            selectinload(CivicIssue.status_history),
            selectinload(CivicIssue.authority),
            selectinload(CivicIssue.department),
        )
        .where(*filters)
        .order_by(distance_expr.asc(), CivicIssue.created_at.desc())
        .limit(limit)
    )

    rows = db.execute(stmt).all()
    return [
        NearbyIssueResponse(
            **_serialize_issue(
                db,
                issue,
                latitude=lat,
                longitude=lon,
                viewer=current_user,
                category_name=cat_name,
            ).model_dump(),
            distance_meters=round(float(distance), 2),
        )
        for issue, lat, lon, cat_name, distance in rows
    ]
