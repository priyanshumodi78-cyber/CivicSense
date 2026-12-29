"""PostGIS jurisdiction lookup and authority/department routing service."""

from dataclasses import dataclass
from uuid import UUID

from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session

from app.models.category_department_mapping import CategoryDepartmentMapping
from app.models.civic_issue import CivicIssue
from app.models.enums import AssignmentStatus, NotificationType
from app.models.government_authority import GovernmentAuthority
from app.models.government_department import GovernmentDepartment
from app.models.issue_assignment import IssueAssignment
from app.models.jurisdiction import Jurisdiction
from app.models.user import User
from app.services.notification_service import (
    notify_authority_admins,
    notify_department_admins,
)


@dataclass(frozen=True)
class RoutingResult:
    """Outcome of spatial jurisdiction & category-department routing."""

    jurisdiction: Jurisdiction | None
    authority: GovernmentAuthority | None
    department: GovernmentDepartment | None
    assignment_status: AssignmentStatus
    remarks: str


def _authority_hierarchy_depth(
    authority_id: UUID,
    parent_map: dict[UUID, UUID | None],
) -> int:
    """Return ancestor depth (0 for root/state, higher for more local child tiers)."""
    depth = 0
    seen: set[UUID] = {authority_id}
    current = parent_map.get(authority_id)
    while current is not None and current not in seen:
        seen.add(current)
        depth += 1
        current = parent_map.get(current)
    return depth


def resolve_jurisdiction_for_point(
    db: Session,
    *,
    latitude: float,
    longitude: float,
) -> tuple[Jurisdiction | None, GovernmentAuthority | None, str]:
    """Identify the responsible authority using boundary-inclusive ST_Covers.

    Overlap resolution order (deterministic, explicit):
      1. Higher `jurisdictions.routing_priority`
      2. Deeper authority hierarchy (child local body beats parent district/state)
      3. Smaller geographic polygon area (more specific boundary)

    If multiple distinct authorities remain tied across all three criteria, returns
    `(None, None, reason)` so the issue is flagged `needs_manual_review` instead of
    silently routing to an arbitrary authority.
    """
    point = func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), 4326)
    area_expr = func.ST_Area(cast(Jurisdiction.boundary, Geography)).label("area_m2")

    stmt = (
        select(Jurisdiction, GovernmentAuthority, area_expr)
        .join(GovernmentAuthority, Jurisdiction.authority_id == GovernmentAuthority.id)
        .where(
            Jurisdiction.is_active.is_(True),
            GovernmentAuthority.is_active.is_(True),
            func.ST_Covers(Jurisdiction.boundary, point),
        )
    )
    matches = db.execute(stmt).all()
    if not matches:
        return None, None, "No verified active jurisdiction covers the reported location."

    if len(matches) == 1:
        jur, auth, _ = matches[0]
        return jur, auth, f"Matched jurisdiction '{jur.name}' ({auth.name})."

    # Build parent lookup map to compute hierarchy depth safely without recursion limits.
    parent_rows = db.execute(
        select(GovernmentAuthority.id, GovernmentAuthority.parent_authority_id)
    ).all()
    parent_map: dict[UUID, UUID | None] = {row[0]: row[1] for row in parent_rows}

    ranked = sorted(
        matches,
        key=lambda item: (
            -int(item[0].routing_priority),
            -_authority_hierarchy_depth(item[1].id, parent_map),
            float(item[2] or 0.0),
        ),
    )

    top_jur, top_auth, top_area = ranked[0]
    top_key = (
        int(top_jur.routing_priority),
        _authority_hierarchy_depth(top_auth.id, parent_map),
        round(float(top_area or 0.0), 1),
    )

    tied_authorities = {
        auth.id
        for jur, auth, area in ranked
        if (
            int(jur.routing_priority),
            _authority_hierarchy_depth(auth.id, parent_map),
            round(float(area or 0.0), 1),
        )
        == top_key
    }
    if len(tied_authorities) > 1:
        return (
            None,
            None,
            "Multiple overlapping jurisdictions matched with equal routing priority; manual review required.",
        )

    return (
        top_jur,
        top_auth,
        f"Matched jurisdiction '{top_jur.name}' ({top_auth.name}) via hierarchy/priority rules.",
    )


def resolve_department_for_category(
    db: Session,
    *,
    authority_id: UUID,
    category_id: int,
) -> GovernmentDepartment | None:
    """Resolve an active department from configurable CategoryDepartmentMapping."""
    stmt = (
        select(GovernmentDepartment)
        .join(
            CategoryDepartmentMapping,
            CategoryDepartmentMapping.department_id == GovernmentDepartment.id,
        )
        .where(
            CategoryDepartmentMapping.authority_id == authority_id,
            CategoryDepartmentMapping.category_id == category_id,
            CategoryDepartmentMapping.is_active.is_(True),
            GovernmentDepartment.is_active.is_(True),
        )
    )
    return db.scalar(stmt)


def auto_route_issue(
    db: Session,
    *,
    issue: CivicIssue,
    latitude: float,
    longitude: float,
    actor: User,
) -> RoutingResult:
    """Attempt spatial jurisdiction and category-department routing inside caller's transaction.

    Never silently routes to an unrelated authority when no boundary matches or when
    boundaries are ambiguously tied.
    """
    jurisdiction, authority, reason = resolve_jurisdiction_for_point(
        db,
        latitude=latitude,
        longitude=longitude,
    )

    if jurisdiction is None or authority is None:
        status = (
            AssignmentStatus.NEEDS_MANUAL_REVIEW
            if "overlapping" in reason.lower()
            else AssignmentStatus.UNASSIGNED
        )
        issue.jurisdiction_id = None
        issue.authority_id = None
        issue.department_id = None
        issue.assigned_official_id = None
        issue.assignment_status = status
        return RoutingResult(
            jurisdiction=None,
            authority=None,
            department=None,
            assignment_status=status,
            remarks=reason,
        )

    department = resolve_department_for_category(
        db,
        authority_id=authority.id,
        category_id=issue.category_id,
    )

    issue.jurisdiction_id = jurisdiction.id
    issue.authority_id = authority.id
    issue.department_id = department.id if department else None
    issue.assigned_official_id = None
    issue.assignment_status = (
        AssignmentStatus.DEPARTMENT_ASSIGNED
        if department is not None
        else AssignmentStatus.AUTHORITY_ASSIGNED
    )

    assignment = IssueAssignment(
        issue_id=issue.id,
        authority_id=authority.id,
        department_id=department.id if department else None,
        assigned_to_user_id=None,
        assigned_by_user_id=actor.id,
        assignment_status=issue.assignment_status,
        is_current=True,
        is_internal=False,
        remarks=reason,
    )
    db.add(assignment)

    notify_authority_admins(
        db,
        authority_id=authority.id,
        issue_id=issue.id,
        notification_type=NotificationType.ISSUE_ASSIGNED_AUTHORITY,
        title="New civic issue assigned to authority",
        message=f"Issue '{issue.title}' was routed to {authority.name}.",
    )
    if department is not None:
        notify_department_admins(
            db,
            authority_id=authority.id,
            department_id=department.id,
            issue_id=issue.id,
            notification_type=NotificationType.ISSUE_ASSIGNED_DEPARTMENT,
            title="New civic issue assigned to department",
            message=f"Issue '{issue.title}' was routed to {department.name}.",
        )

    return RoutingResult(
        jurisdiction=jurisdiction,
        authority=authority,
        department=department,
        assignment_status=issue.assignment_status,
        remarks=reason,
    )
