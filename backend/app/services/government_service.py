"""Service layer for government authorities, jurisdictions, departments, officials, and routing assignments."""

from datetime import datetime, timezone
import json
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.deps import (
    get_active_memberships,
    has_authority_scope,
    has_department_scope,
    is_platform_admin,
)
from app.core.exceptions import (
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)
from app.core.security import hash_password
from app.models.category_department_mapping import CategoryDepartmentMapping
from app.models.civic_issue import CivicIssue
from app.models.enums import (
    GOVERNMENT_ROLES,
    AssignmentStatus,
    IssueStatus,
    NotificationType,
    UserRole,
)
from app.models.government_authority import GovernmentAuthority
from app.models.government_department import GovernmentDepartment
from app.models.government_official_assignment import GovernmentOfficialAssignment
from app.models.issue_assignment import IssueAssignment
from app.models.issue_category import IssueCategory
from app.models.jurisdiction import Jurisdiction
from app.models.user import User
from app.schemas.government import (
    AuthorityCreateRequest,
    AuthorityUpdateRequest,
    CategoryDepartmentMappingCreateRequest,
    DepartmentCreateRequest,
    DepartmentUpdateRequest,
    IssueAssignmentCreateRequest,
    IssueAssignmentUpdateRequest,
    IssueReassignRequest,
    JurisdictionCreateRequest,
    JurisdictionResponse,
    OfficialAccountCreateRequest,
    OfficialMembershipCreateRequest,
    OfficialMembershipResponse,
    OfficialMembershipUpdateRequest,
)
from app.services.notification_service import (
    create_notification,
    notify_authority_admins,
    notify_department_admins,
)


def _assert_no_hierarchy_cycle(
    db: Session,
    *,
    authority_id: UUID | None,
    parent_authority_id: UUID | None,
) -> None:
    if parent_authority_id is None:
        return
    if authority_id is not None and authority_id == parent_authority_id:
        raise BadRequestError("An authority cannot be its own parent.")
    parent = db.get(GovernmentAuthority, parent_authority_id)
    if parent is None:
        raise BadRequestError("Parent government authority not found.")

    seen: set[UUID] = set()
    if authority_id is not None:
        seen.add(authority_id)
    current: GovernmentAuthority | None = parent
    while current is not None:
        if current.id in seen:
            raise BadRequestError("Authority hierarchy cannot contain cycles.")
        seen.add(current.id)
        if current.parent_authority_id is None:
            break
        current = db.get(GovernmentAuthority, current.parent_authority_id)


# ---------------------------------------------------------------------------
# Authorities
# ---------------------------------------------------------------------------


def list_authorities(
    db: Session,
    *,
    current_user: User,
    include_inactive: bool = False,
) -> list[GovernmentAuthority]:
    stmt = select(GovernmentAuthority)
    if not include_inactive or not is_platform_admin(current_user):
        stmt = stmt.where(GovernmentAuthority.is_active.is_(True))
    if not is_platform_admin(current_user):
        memberships = get_active_memberships(db, current_user.id)
        allowed_ids = {m.authority_id for m in memberships}
        if not allowed_ids:
            return []
        stmt = stmt.where(GovernmentAuthority.id.in_(allowed_ids))
    return list(db.scalars(stmt.order_by(GovernmentAuthority.name)).all())


def get_authority(
    db: Session,
    *,
    authority_id: UUID,
    current_user: User,
) -> GovernmentAuthority:
    authority = db.get(GovernmentAuthority, authority_id)
    if authority is None:
        raise NotFoundError("Government authority not found.")
    if not has_authority_scope(db, current_user, authority_id):
        raise AuthorizationError("You do not have access to this government authority.")
    return authority


def create_authority(
    db: Session,
    *,
    payload: AuthorityCreateRequest,
    current_user: User,
) -> GovernmentAuthority:
    if not is_platform_admin(current_user):
        raise AuthorizationError("Platform administrator privileges are required.")
    _assert_no_hierarchy_cycle(
        db,
        authority_id=None,
        parent_authority_id=payload.parent_authority_id,
    )
    authority = GovernmentAuthority(**payload.model_dump())
    db.add(authority)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("An authority with that official_code already exists.") from exc
    db.refresh(authority)
    return authority


def update_authority(
    db: Session,
    *,
    authority_id: UUID,
    payload: AuthorityUpdateRequest,
    current_user: User,
) -> GovernmentAuthority:
    if not is_platform_admin(current_user):
        raise AuthorizationError("Platform administrator privileges are required.")
    authority = db.get(GovernmentAuthority, authority_id)
    if authority is None:
        raise NotFoundError("Government authority not found.")

    update_data = payload.model_dump(exclude_unset=True)
    if "parent_authority_id" in update_data:
        _assert_no_hierarchy_cycle(
            db,
            authority_id=authority.id,
            parent_authority_id=update_data["parent_authority_id"],
        )

    for key, value in update_data.items():
        setattr(authority, key, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("An authority with that official_code already exists.") from exc
    db.refresh(authority)
    return authority


# ---------------------------------------------------------------------------
# Jurisdictions (PostGIS MULTIPOLYGON validation + storage)
# ---------------------------------------------------------------------------


def _serialize_jurisdiction(jur: Jurisdiction, geojson_str: str | None) -> JurisdictionResponse:
    return JurisdictionResponse(
        id=jur.id,
        authority_id=jur.authority_id,
        name=jur.name,
        routing_priority=jur.routing_priority,
        is_active=jur.is_active,
        geojson=json.loads(geojson_str) if geojson_str else None,
        created_at=jur.created_at,
        updated_at=jur.updated_at,
    )


def create_jurisdiction(
    db: Session,
    *,
    payload: JurisdictionCreateRequest,
    current_user: User,
) -> JurisdictionResponse:
    if not is_platform_admin(current_user):
        raise AuthorizationError("Platform administrator privileges are required.")
    authority = db.get(GovernmentAuthority, payload.authority_id)
    if authority is None:
        raise BadRequestError("Government authority not found.")

    geom_type = payload.geojson.get("type")
    if geom_type not in {"Polygon", "MultiPolygon"}:
        raise BadRequestError("Jurisdiction GeoJSON must be a Polygon or MultiPolygon.")

    geojson_text = json.dumps(payload.geojson)
    try:
        geom_expr = func.ST_Multi(func.ST_SetSRID(func.ST_GeomFromGeoJSON(geojson_text), 4326))
        validation = db.execute(
            select(
                func.ST_IsValid(geom_expr),
                func.ST_IsValidReason(geom_expr),
                func.ST_IsEmpty(geom_expr),
            )
        ).one()
    except Exception as exc:
        db.rollback()
        raise BadRequestError("Invalid GeoJSON geometry payload.") from exc

    is_valid, reason, is_empty = validation
    if is_empty or not is_valid:
        raise BadRequestError(f"Invalid jurisdiction geometry: {reason or 'empty geometry'}.")

    jur = Jurisdiction(
        authority_id=payload.authority_id,
        name=payload.name,
        boundary=geom_expr,
        routing_priority=payload.routing_priority,
        is_active=payload.is_active,
    )
    db.add(jur)
    db.commit()

    row = db.execute(
        select(Jurisdiction, func.ST_AsGeoJSON(Jurisdiction.boundary)).where(
            Jurisdiction.id == jur.id
        )
    ).one()
    return _serialize_jurisdiction(row[0], row[1])


def list_authority_jurisdictions(
    db: Session,
    *,
    authority_id: UUID,
    current_user: User,
) -> list[JurisdictionResponse]:
    if not has_authority_scope(db, current_user, authority_id):
        raise AuthorizationError("You do not have access to this authority's jurisdictions.")
    rows = db.execute(
        select(Jurisdiction, func.ST_AsGeoJSON(Jurisdiction.boundary))
        .where(Jurisdiction.authority_id == authority_id)
        .order_by(Jurisdiction.name)
    ).all()
    return [_serialize_jurisdiction(jur, gj) for jur, gj in rows]


# ---------------------------------------------------------------------------
# Departments
# ---------------------------------------------------------------------------


def list_departments(
    db: Session,
    *,
    authority_id: UUID | None,
    current_user: User,
) -> list[GovernmentDepartment]:
    stmt = select(GovernmentDepartment)
    if authority_id is not None:
        if not has_authority_scope(db, current_user, authority_id):
            raise AuthorizationError("You do not have access to this authority's departments.")
        stmt = stmt.where(GovernmentDepartment.authority_id == authority_id)
    elif not is_platform_admin(current_user):
        memberships = get_active_memberships(db, current_user.id)
        allowed_auth_ids = {m.authority_id for m in memberships}
        if not allowed_auth_ids:
            return []
        stmt = stmt.where(GovernmentDepartment.authority_id.in_(allowed_auth_ids))
    return list(db.scalars(stmt.order_by(GovernmentDepartment.name)).all())


def create_department(
    db: Session,
    *,
    payload: DepartmentCreateRequest,
    current_user: User,
) -> GovernmentDepartment:
    if not has_authority_scope(
        db, current_user, payload.authority_id, require_authority_level=True
    ):
        raise AuthorizationError("Authority or platform admin privileges are required.")
    if db.get(GovernmentAuthority, payload.authority_id) is None:
        raise BadRequestError("Government authority not found.")

    department = GovernmentDepartment(**payload.model_dump())
    db.add(department)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A department with this name or code already exists in the authority."
        ) from exc
    db.refresh(department)
    return department


def update_department(
    db: Session,
    *,
    department_id: UUID,
    payload: DepartmentUpdateRequest,
    current_user: User,
) -> GovernmentDepartment:
    department = db.get(GovernmentDepartment, department_id)
    if department is None:
        raise NotFoundError("Government department not found.")
    if not has_authority_scope(
        db, current_user, department.authority_id, require_authority_level=True
    ):
        raise AuthorizationError("Authority or platform admin privileges are required.")

    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(department, key, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A department with this name or code already exists in the authority."
        ) from exc
    db.refresh(department)
    return department


# ---------------------------------------------------------------------------
# Category-to-Department Mapping
# ---------------------------------------------------------------------------


def upsert_category_department_mapping(
    db: Session,
    *,
    payload: CategoryDepartmentMappingCreateRequest,
    current_user: User,
) -> CategoryDepartmentMapping:
    if not has_authority_scope(
        db, current_user, payload.authority_id, require_authority_level=True
    ):
        raise AuthorizationError("Authority or platform admin privileges are required.")
    if db.get(IssueCategory, payload.category_id) is None:
        raise BadRequestError("Issue category not found.")
    department = db.get(GovernmentDepartment, payload.department_id)
    if department is None or department.authority_id != payload.authority_id:
        raise BadRequestError("Department must belong to the specified authority.")

    existing = db.scalar(
        select(CategoryDepartmentMapping).where(
            CategoryDepartmentMapping.authority_id == payload.authority_id,
            CategoryDepartmentMapping.category_id == payload.category_id,
        )
    )
    if existing is not None:
        existing.department_id = payload.department_id
        existing.is_active = payload.is_active
        db.commit()
        db.refresh(existing)
        return existing

    mapping = CategoryDepartmentMapping(**payload.model_dump())
    db.add(mapping)
    db.commit()
    db.refresh(mapping)
    return mapping


def list_category_department_mappings(
    db: Session,
    *,
    authority_id: UUID,
    current_user: User,
) -> list[CategoryDepartmentMapping]:
    if not has_authority_scope(db, current_user, authority_id):
        raise AuthorizationError("You do not have access to this authority's mappings.")
    stmt = select(CategoryDepartmentMapping).where(
        CategoryDepartmentMapping.authority_id == authority_id
    )
    return list(db.scalars(stmt).all())


# ---------------------------------------------------------------------------
# Government Official Accounts & Memberships
# ---------------------------------------------------------------------------


def _serialize_membership(
    membership: GovernmentOfficialAssignment,
    user: User | None = None,
) -> OfficialMembershipResponse:
    u = user or membership.user
    return OfficialMembershipResponse(
        id=membership.id,
        user_id=membership.user_id,
        authority_id=membership.authority_id,
        department_id=membership.department_id,
        designation=membership.designation,
        is_verified=membership.is_verified,
        is_active=membership.is_active,
        user_full_name=u.full_name if u else None,
        user_email=u.email if u else None,
        user_role=u.role if u else None,
        official_verified=u.official_verified if u else None,
        created_at=membership.created_at,
        updated_at=membership.updated_at,
    )


def create_official_account(
    db: Session,
    *,
    payload: OfficialAccountCreateRequest,
    current_user: User,
) -> User:
    if not is_platform_admin(current_user):
        raise AuthorizationError("Platform administrator privileges are required.")
    if payload.role not in GOVERNMENT_ROLES:
        raise BadRequestError("Official account role must be a government role.")

    now = datetime.now(timezone.utc) if payload.official_verified else None
    user = User(
        full_name=payload.full_name.strip(),
        email=payload.email,
        hashed_password=hash_password(payload.password),
        phone_number=payload.phone_number,
        role=payload.role,
        employee_id=payload.employee_id,
        is_active=payload.is_active,
        is_verified=payload.official_verified,
        official_verified=payload.official_verified,
        official_verified_at=now,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("An account with this email or employee ID already exists.") from exc
    db.refresh(user)
    return user


def list_official_memberships(
    db: Session,
    *,
    authority_id: UUID | None,
    current_user: User,
) -> list[OfficialMembershipResponse]:
    stmt = select(GovernmentOfficialAssignment, User).join(
        User, GovernmentOfficialAssignment.user_id == User.id
    )
    if authority_id is not None:
        if not has_authority_scope(db, current_user, authority_id):
            raise AuthorizationError("You do not have access to officials in this authority.")
        stmt = stmt.where(GovernmentOfficialAssignment.authority_id == authority_id)
    elif not is_platform_admin(current_user):
        memberships = get_active_memberships(db, current_user.id)
        allowed_auth_ids = {m.authority_id for m in memberships}
        if not allowed_auth_ids:
            return []
        stmt = stmt.where(GovernmentOfficialAssignment.authority_id.in_(allowed_auth_ids))

    rows = db.execute(stmt.order_by(User.full_name)).all()
    return [_serialize_membership(m, u) for m, u in rows]


def create_official_membership(
    db: Session,
    *,
    payload: OfficialMembershipCreateRequest,
    current_user: User,
) -> OfficialMembershipResponse:
    if not has_authority_scope(
        db, current_user, payload.authority_id, require_authority_level=True
    ):
        raise AuthorizationError("Authority or platform admin privileges are required.")

    user = db.get(User, payload.user_id)
    if user is None:
        raise BadRequestError("User account not found.")
    if user.role not in GOVERNMENT_ROLES:
        raise BadRequestError("Membership can only be assigned to government portal accounts.")

    if db.get(GovernmentAuthority, payload.authority_id) is None:
        raise BadRequestError("Government authority not found.")

    if payload.department_id is not None:
        dept = db.get(GovernmentDepartment, payload.department_id)
        if dept is None or dept.authority_id != payload.authority_id:
            raise BadRequestError("Department must belong to the specified authority.")

    membership = GovernmentOfficialAssignment(**payload.model_dump())
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return _serialize_membership(membership, user)


def update_official_membership(
    db: Session,
    *,
    membership_id: UUID,
    payload: OfficialMembershipUpdateRequest,
    current_user: User,
) -> OfficialMembershipResponse:
    membership = db.get(GovernmentOfficialAssignment, membership_id)
    if membership is None:
        raise NotFoundError("Official membership not found.")
    if not has_authority_scope(
        db, current_user, membership.authority_id, require_authority_level=True
    ):
        raise AuthorizationError("Authority or platform admin privileges are required.")

    update_data = payload.model_dump(exclude_unset=True)
    if "department_id" in update_data and update_data["department_id"] is not None:
        dept = db.get(GovernmentDepartment, update_data["department_id"])
        if dept is None or dept.authority_id != membership.authority_id:
            raise BadRequestError("Department must belong to the membership's authority.")

    for key, value in update_data.items():
        setattr(membership, key, value)
    db.commit()
    db.refresh(membership)
    return _serialize_membership(membership, db.get(User, membership.user_id))


# ---------------------------------------------------------------------------
# Issue Assignments & Reassignment
# ---------------------------------------------------------------------------


def _validate_target_official(
    db: Session,
    *,
    user_id: UUID,
    authority_id: UUID,
    department_id: UUID | None,
) -> User:
    target = db.get(User, user_id)
    if target is None or not target.is_active:
        raise BadRequestError("Target official account does not exist or is inactive.")
    if target.role not in GOVERNMENT_ROLES or (
        not is_platform_admin(target) and not target.official_verified
    ):
        raise BadRequestError("Target user is not a verified government official.")
    if not has_department_scope(db, target, authority_id, department_id):
        raise BadRequestError(
            "Target official does not have an active verified membership for that authority/department."
        )
    return target


def _mark_previous_assignments_non_current(db: Session, issue_id: UUID) -> None:
    prev = db.scalars(
        select(IssueAssignment).where(
            IssueAssignment.issue_id == issue_id,
            IssueAssignment.is_current.is_(True),
        )
    ).all()
    now = datetime.now(timezone.utc)
    for row in prev:
        row.is_current = False
        if row.completed_at is None:
            row.completed_at = now


def _resolve_assignment_status(
    *,
    explicit_status: AssignmentStatus | None,
    department_id: UUID | None,
    assigned_to_user_id: UUID | None,
    is_reassignment: bool = False,
) -> AssignmentStatus:
    if explicit_status is not None:
        return explicit_status
    if is_reassignment:
        return AssignmentStatus.REASSIGNED
    if assigned_to_user_id is not None:
        return AssignmentStatus.OFFICIAL_ASSIGNED
    if department_id is not None:
        return AssignmentStatus.DEPARTMENT_ASSIGNED
    return AssignmentStatus.AUTHORITY_ASSIGNED


def list_issue_assignment_history(
    db: Session,
    *,
    issue_id: UUID,
    current_user: User,
) -> list[IssueAssignment]:
    """Return full assignment history for an issue within the official's authorized scope."""
    issue = db.get(CivicIssue, issue_id)
    if issue is None:
        raise NotFoundError("Civic issue not found.")
    if not is_platform_admin(current_user):
        if issue.authority_id is None or not has_department_scope(
            db, current_user, issue.authority_id, issue.department_id
        ):
            raise AuthorizationError("You do not have access to this issue's assignment history.")
    stmt = (
        select(IssueAssignment)
        .where(IssueAssignment.issue_id == issue_id)
        .order_by(IssueAssignment.assigned_at.desc())
    )
    return list(db.scalars(stmt).all())


def assign_issue(
    db: Session,
    *,
    payload: IssueAssignmentCreateRequest,
    current_user: User,
) -> IssueAssignment:
    issue = db.get(CivicIssue, payload.issue_id)
    if issue is None:
        raise NotFoundError("Civic issue not found.")

    if not is_platform_admin(current_user):
        # Authority/department admins can only assign within their authorized authority.
        if current_user.role not in {UserRole.AUTHORITY_ADMIN, UserRole.DEPARTMENT_ADMIN}:
            raise AuthorizationError("Insufficient privileges to assign complaints.")
        if not has_department_scope(
            db, current_user, payload.authority_id, payload.department_id
        ):
            raise AuthorizationError("Cannot assign complaints outside your authorized scope.")

    authority = db.get(GovernmentAuthority, payload.authority_id)
    if authority is None or not authority.is_active:
        raise BadRequestError("Target government authority does not exist or is inactive.")

    if payload.department_id is not None:
        dept = db.get(GovernmentDepartment, payload.department_id)
        if dept is None or dept.authority_id != authority.id or not dept.is_active:
            raise BadRequestError("Target department does not belong to the authority or is inactive.")

    target_official: User | None = None
    if payload.assigned_to_user_id is not None:
        target_official = _validate_target_official(
            db,
            user_id=payload.assigned_to_user_id,
            authority_id=authority.id,
            department_id=payload.department_id,
        )

    new_assignment_status = _resolve_assignment_status(
        explicit_status=payload.assignment_status,
        department_id=payload.department_id,
        assigned_to_user_id=payload.assigned_to_user_id,
    )

    _mark_previous_assignments_non_current(db, issue.id)
    assignment = IssueAssignment(
        issue_id=issue.id,
        authority_id=authority.id,
        department_id=payload.department_id,
        assigned_to_user_id=payload.assigned_to_user_id,
        assigned_by_user_id=current_user.id,
        assignment_status=new_assignment_status,
        is_current=True,
        is_internal=payload.is_internal,
        remarks=payload.remarks,
    )
    db.add(assignment)

    issue.authority_id = authority.id
    issue.department_id = payload.department_id
    issue.assigned_official_id = payload.assigned_to_user_id
    issue.assignment_status = new_assignment_status

    notify_authority_admins(
        db,
        authority_id=authority.id,
        issue_id=issue.id,
        notification_type=NotificationType.ISSUE_ASSIGNED_AUTHORITY,
        title="Complaint assigned to authority",
        message=f"Issue '{issue.title}' has been assigned to {authority.name}.",
        exclude_user_id=current_user.id,
    )
    if payload.department_id is not None:
        notify_department_admins(
            db,
            authority_id=authority.id,
            department_id=payload.department_id,
            issue_id=issue.id,
            notification_type=NotificationType.ISSUE_ASSIGNED_DEPARTMENT,
            title="Complaint assigned to department",
            message=f"Issue '{issue.title}' has been assigned to your department.",
            exclude_user_id=current_user.id,
        )
    if target_official is not None:
        create_notification(
            db,
            recipient_user_id=target_official.id,
            issue_id=issue.id,
            notification_type=NotificationType.ISSUE_ASSIGNED_OFFICIAL,
            title="New complaint assigned to you",
            message=f"You have been assigned to handle issue '{issue.title}'.",
        )

    db.commit()
    db.refresh(assignment)
    return assignment


def update_assignment(
    db: Session,
    *,
    assignment_id: UUID,
    payload: IssueAssignmentUpdateRequest,
    current_user: User,
) -> IssueAssignment:
    assignment = db.get(IssueAssignment, assignment_id)
    if assignment is None:
        raise NotFoundError("Issue assignment not found.")
    if not has_department_scope(
        db, current_user, assignment.authority_id, assignment.department_id
    ):
        raise AuthorizationError("Cannot modify an assignment outside your authorized scope.")

    issue = db.get(CivicIssue, assignment.issue_id)
    if issue is None:
        raise NotFoundError("Associated civic issue not found.")

    update_data = payload.model_dump(exclude_unset=True)
    new_department_id = update_data.get("department_id", assignment.department_id)
    new_official_id = update_data.get("assigned_to_user_id", assignment.assigned_to_user_id)

    if "department_id" in update_data and new_department_id is not None:
        dept = db.get(GovernmentDepartment, new_department_id)
        if dept is None or dept.authority_id != assignment.authority_id or not dept.is_active:
            raise BadRequestError("Department does not belong to this authority or is inactive.")

    target_official: User | None = None
    if "assigned_to_user_id" in update_data and new_official_id is not None:
        target_official = _validate_target_official(
            db,
            user_id=new_official_id,
            authority_id=assignment.authority_id,
            department_id=new_department_id,
        )

    new_status = _resolve_assignment_status(
        explicit_status=update_data.get("assignment_status"),
        department_id=new_department_id,
        assigned_to_user_id=new_official_id,
    )

    # Record an immutable new row if assignment fields changed, preserving history.
    assignment.is_current = False
    assignment.completed_at = datetime.now(timezone.utc)

    updated = IssueAssignment(
        issue_id=issue.id,
        authority_id=assignment.authority_id,
        department_id=new_department_id,
        assigned_to_user_id=new_official_id,
        assigned_by_user_id=current_user.id,
        assignment_status=new_status,
        is_current=True,
        is_internal=update_data.get("is_internal", False),
        remarks=update_data.get("remarks"),
    )
    db.add(updated)

    issue.department_id = new_department_id
    issue.assigned_official_id = new_official_id
    issue.assignment_status = new_status
    if new_status in {AssignmentStatus.RESOLVED, AssignmentStatus.REJECTED}:
        updated.completed_at = datetime.now(timezone.utc)

    if "department_id" in update_data and new_department_id is not None:
        notify_department_admins(
            db,
            authority_id=assignment.authority_id,
            department_id=new_department_id,
            issue_id=issue.id,
            notification_type=NotificationType.ISSUE_ASSIGNED_DEPARTMENT,
            title="Complaint updated for department",
            message=f"Issue '{issue.title}' assignment was updated for your department.",
            exclude_user_id=current_user.id,
        )
    if target_official is not None:
        create_notification(
            db,
            recipient_user_id=target_official.id,
            issue_id=issue.id,
            notification_type=NotificationType.ISSUE_ASSIGNED_OFFICIAL,
            title="Complaint assigned to you",
            message=f"You have been assigned to issue '{issue.title}'.",
        )

    db.commit()
    db.refresh(updated)
    return updated


def reassign_issue(
    db: Session,
    *,
    issue_id: UUID,
    payload: IssueReassignRequest,
    current_user: User,
) -> IssueAssignment:
    issue = db.get(CivicIssue, issue_id)
    if issue is None:
        raise NotFoundError("Civic issue not found.")

    if not is_platform_admin(current_user):
        if current_user.role not in {UserRole.AUTHORITY_ADMIN, UserRole.DEPARTMENT_ADMIN}:
            raise AuthorizationError("Insufficient privileges to reassign complaints.")
        if issue.authority_id is None or not has_department_scope(
            db, current_user, issue.authority_id, issue.department_id
        ):
            raise AuthorizationError("Cannot reassign a complaint outside your current scope.")
        if current_user.role == UserRole.DEPARTMENT_ADMIN and payload.authority_id != issue.authority_id:
            raise AuthorizationError("Department admins cannot reassign across authorities.")

    authority = db.get(GovernmentAuthority, payload.authority_id)
    if authority is None or not authority.is_active:
        raise BadRequestError("Target government authority does not exist or is inactive.")

    if payload.department_id is not None:
        dept = db.get(GovernmentDepartment, payload.department_id)
        if dept is None or dept.authority_id != authority.id or not dept.is_active:
            raise BadRequestError("Target department does not belong to the authority or is inactive.")

    target_official: User | None = None
    if payload.assigned_to_user_id is not None:
        target_official = _validate_target_official(
            db,
            user_id=payload.assigned_to_user_id,
            authority_id=authority.id,
            department_id=payload.department_id,
        )

    _mark_previous_assignments_non_current(db, issue.id)
    new_assignment = IssueAssignment(
        issue_id=issue.id,
        authority_id=authority.id,
        department_id=payload.department_id,
        assigned_to_user_id=payload.assigned_to_user_id,
        assigned_by_user_id=current_user.id,
        assignment_status=AssignmentStatus.REASSIGNED,
        is_current=True,
        is_internal=payload.is_internal,
        remarks=payload.remarks,
    )
    db.add(new_assignment)

    issue.authority_id = authority.id
    issue.department_id = payload.department_id
    issue.assigned_official_id = payload.assigned_to_user_id
    issue.assignment_status = AssignmentStatus.REASSIGNED

    # Notify citizen and target official/department/authority about reassignment.
    create_notification(
        db,
        recipient_user_id=issue.citizen_id,
        issue_id=issue.id,
        notification_type=NotificationType.ISSUE_REASSIGNED,
        title="Complaint reassigned",
        message=f"Your issue '{issue.title}' has been reassigned to {authority.name}.",
    )
    notify_authority_admins(
        db,
        authority_id=authority.id,
        issue_id=issue.id,
        notification_type=NotificationType.ISSUE_REASSIGNED,
        title="Complaint reassigned to your authority",
        message=f"Issue '{issue.title}' was reassigned to {authority.name}.",
        exclude_user_id=current_user.id,
    )
    if target_official is not None:
        create_notification(
            db,
            recipient_user_id=target_official.id,
            issue_id=issue.id,
            notification_type=NotificationType.ISSUE_ASSIGNED_OFFICIAL,
            title="Reassigned complaint assigned to you",
            message=f"Issue '{issue.title}' has been reassigned to you.",
        )

    db.commit()
    db.refresh(new_assignment)
    return new_assignment
