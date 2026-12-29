"""Centralized RBAC scoping and filter validation for CivicSense analytics queries."""

from dataclasses import dataclass
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.analytics.metrics import to_utc_end_exclusive, to_utc_start
from app.api.v1.deps import (
    get_active_memberships,
    is_platform_admin,
)
from app.core.config import get_settings
from app.core.exceptions import AuthorizationError, BadRequestError, NotFoundError
from app.models.civic_issue import CivicIssue
from app.models.enums import GOVERNMENT_ROLES, IssueSeverity, IssueStatus, UserRole
from app.models.government_department import GovernmentDepartment
from app.models.jurisdiction import Jurisdiction
from app.models.user import User


@dataclass(frozen=True)
class AnalyticsFilters:
    """Validated query parameters shared across analytics aggregations."""

    start_date: date | None = None
    end_date: date | None = None
    category_id: int | None = None
    severity: IssueSeverity | None = None
    status: IssueStatus | None = None
    department_id: UUID | None = None
    jurisdiction_id: UUID | None = None
    authority_id: UUID | None = None


@dataclass(frozen=True)
class ResolvedScope:
    """Authorized authority/department scope for a government analytics caller."""

    is_platform_admin: bool
    authority_ids: frozenset[UUID]
    # True for authority-wide memberships (authority_admin or membership.department_id IS NULL)
    authority_wide_ids: frozenset[UUID]
    # Exact (authority_id, department_id) pairs for department-scoped users
    department_pairs: frozenset[tuple[UUID, UUID]]

    @property
    def is_empty(self) -> bool:
        return (
            not self.is_platform_admin
            and not self.authority_wide_ids
            and not self.department_pairs
        )


def resolve_government_scope(db: Session, user: User) -> ResolvedScope:
    """Resolve the active, verified RBAC scope for a government portal user."""
    if is_platform_admin(user):
        return ResolvedScope(
            is_platform_admin=True,
            authority_ids=frozenset(),
            authority_wide_ids=frozenset(),
            department_pairs=frozenset(),
        )

    if user.role not in GOVERNMENT_ROLES or not user.official_verified:
        raise AuthorizationError("Government portal privileges are required.")

    memberships = get_active_memberships(db, user.id)
    authority_ids: set[UUID] = set()
    authority_wide_ids: set[UUID] = set()
    department_pairs: set[tuple[UUID, UUID]] = set()

    for m in memberships:
        authority_ids.add(m.authority_id)
        if user.role == UserRole.AUTHORITY_ADMIN or m.department_id is None:
            authority_wide_ids.add(m.authority_id)
        else:
            department_pairs.add((m.authority_id, m.department_id))

    return ResolvedScope(
        is_platform_admin=False,
        authority_ids=frozenset(authority_ids),
        authority_wide_ids=frozenset(authority_wide_ids),
        department_pairs=frozenset(department_pairs),
    )


def validate_date_range(
    start_date: date | None,
    end_date: date | None,
    *,
    default_days: int | None = None,
) -> tuple[date | None, date | None]:
    """Validate inclusive date bounds against ANALYTICS_MAX_DATE_RANGE_DAYS."""
    settings = get_settings()
    max_days = settings.ANALYTICS_MAX_DATE_RANGE_DAYS

    if default_days is not None and start_date is None and end_date is None:
        end_date = date.today()
        start_date = end_date - timedelta(days=default_days)

    if start_date is not None and end_date is not None:
        if start_date > end_date:
            raise BadRequestError("start_date must be on or before end_date.")
        if (end_date - start_date).days > max_days:
            raise BadRequestError(
                f"Date range exceeds the maximum allowed {max_days} days."
            )
    elif start_date is not None and end_date is None:
        if (date.today() - start_date).days > max_days:
            raise BadRequestError(
                f"start_date is older than the maximum allowed window of {max_days} days."
            )
    elif start_date is None and end_date is not None:
        start_date = end_date - timedelta(days=min(90, max_days))

    return start_date, end_date


def _assert_scope_for_filters(
    db: Session,
    scope: ResolvedScope,
    filters: AnalyticsFilters,
) -> None:
    """Reject explicit department/authority/jurisdiction filters outside caller's RBAC scope."""
    if scope.is_platform_admin:
        return

    if filters.authority_id is not None and filters.authority_id not in scope.authority_ids:
        raise AuthorizationError("You do not have permission to view analytics for this authority.")

    if filters.department_id is not None:
        dept = db.get(GovernmentDepartment, filters.department_id)
        if dept is None:
            raise NotFoundError("Government department not found.")
        in_wide = dept.authority_id in scope.authority_wide_ids
        in_pair = (dept.authority_id, dept.id) in scope.department_pairs
        if not (in_wide or in_pair):
            raise AuthorizationError(
                "You do not have permission to view analytics for this department."
            )

    if filters.jurisdiction_id is not None:
        jur = db.get(Jurisdiction, filters.jurisdiction_id)
        if jur is None:
            raise NotFoundError("Jurisdiction not found.")
        if jur.authority_id not in scope.authority_ids:
            raise AuthorizationError(
                "You do not have permission to view analytics for this jurisdiction."
            )


def build_government_conditions(
    db: Session,
    scope: ResolvedScope,
    filters: AnalyticsFilters,
) -> list[ColumnElement[bool]]:
    """Build parameterized SQLAlchemy WHERE conditions enforcing RBAC and validated filters."""
    validate_date_range(filters.start_date, filters.end_date)
    _assert_scope_for_filters(db, scope, filters)

    clauses: list[ColumnElement[bool]] = []

    if not scope.is_platform_admin:
        scope_options: list[ColumnElement[bool]] = []
        if scope.authority_wide_ids:
            scope_options.append(CivicIssue.authority_id.in_(scope.authority_wide_ids))
        for auth_id, dept_id in scope.department_pairs:
            scope_options.append(
                and_(
                    CivicIssue.authority_id == auth_id,
                    CivicIssue.department_id == dept_id,
                )
            )
        if not scope_options:
            # Verified official without any active membership sees zero records.
            clauses.append(CivicIssue.id.is_(None))
        else:
            clauses.append(or_(*scope_options))

    if filters.start_date is not None:
        clauses.append(CivicIssue.created_at >= to_utc_start(filters.start_date))
    if filters.end_date is not None:
        clauses.append(CivicIssue.created_at < to_utc_end_exclusive(filters.end_date))
    if filters.category_id is not None:
        clauses.append(CivicIssue.category_id == filters.category_id)
    if filters.severity is not None:
        clauses.append(CivicIssue.severity == filters.severity)
    if filters.status is not None:
        clauses.append(CivicIssue.status == filters.status)
    if filters.authority_id is not None:
        clauses.append(CivicIssue.authority_id == filters.authority_id)
    if filters.department_id is not None:
        clauses.append(CivicIssue.department_id == filters.department_id)
    if filters.jurisdiction_id is not None:
        clauses.append(CivicIssue.jurisdiction_id == filters.jurisdiction_id)

    return clauses


def build_citizen_conditions(
    *,
    citizen_id: UUID,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[ColumnElement[bool]]:
    """Build parameterized WHERE conditions strictly isolating a citizen's own complaints."""
    validate_date_range(start_date, end_date)
    clauses: list[ColumnElement[bool]] = [CivicIssue.citizen_id == citizen_id]
    if start_date is not None:
        clauses.append(CivicIssue.created_at >= to_utc_start(start_date))
    if end_date is not None:
        clauses.append(CivicIssue.created_at < to_utc_end_exclusive(end_date))
    return clauses


def get_authorized_department_ids(db: Session, scope: ResolvedScope) -> list[UUID] | None:
    """Return list of department IDs visible to caller, or None if platform admin (all)."""
    if scope.is_platform_admin:
        return None
    dept_ids: set[UUID] = {dept_id for _, dept_id in scope.department_pairs}
    if scope.authority_wide_ids:
        rows = db.scalars(
            select(GovernmentDepartment.id).where(
                GovernmentDepartment.authority_id.in_(scope.authority_wide_ids)
            )
        ).all()
        dept_ids.update(rows)
    return list(dept_ids)
