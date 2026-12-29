"""PostgreSQL SQLAlchemy aggregate queries for CivicSense Phase 5 analytics."""

from collections import defaultdict
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import and_, case, func, literal, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.analytics.metrics import (
    AggregationPeriod,
    PERIOD_TO_DATE_TRUNC,
    compute_resolution_rate,
    format_period_key,
    round_hours,
)
from app.analytics.queries import ResolvedScope, get_authorized_department_ids
from app.models.civic_issue import CivicIssue
from app.models.enums import AssignmentStatus, IssueSeverity, IssueStatus
from app.models.government_authority import GovernmentAuthority
from app.models.government_department import GovernmentDepartment
from app.models.issue_category import IssueCategory

_OPEN_STATUSES = (IssueStatus.REPORTED, IssueStatus.VERIFIED, IssueStatus.IN_PROGRESS)
_HIGH_SEVERITIES = (IssueSeverity.HIGH, IssueSeverity.CRITICAL)
_SEVERITY_ORDER = (
    IssueSeverity.LOW,
    IssueSeverity.MEDIUM,
    IssueSeverity.HIGH,
    IssueSeverity.CRITICAL,
)
_STATUS_ORDER = (
    IssueStatus.REPORTED,
    IssueStatus.VERIFIED,
    IssueStatus.IN_PROGRESS,
    IssueStatus.RESOLVED,
    IssueStatus.REJECTED,
)


def fetch_overview_kpis(
    db: Session,
    conditions: list[ColumnElement[bool]],
) -> dict:
    """Compute core KPIs in a single PostgreSQL aggregation query."""
    now_utc = datetime.now(timezone.utc)
    res_hours_expr = case(
        (
            and_(
                CivicIssue.status == IssueStatus.RESOLVED,
                CivicIssue.resolved_at.is_not(None),
                CivicIssue.resolved_at >= CivicIssue.created_at,
            ),
            func.extract("epoch", CivicIssue.resolved_at - CivicIssue.created_at) / 3600.0,
        ),
        else_=None,
    )
    pending_hours_expr = case(
        (
            CivicIssue.status.in_(_OPEN_STATUSES),
            func.extract("epoch", literal(now_utc) - CivicIssue.created_at) / 3600.0,
        ),
        else_=None,
    )

    stmt = select(
        func.count(CivicIssue.id).label("total"),
        func.count(CivicIssue.id)
        .filter(CivicIssue.status == IssueStatus.REPORTED)
        .label("reported"),
        func.count(CivicIssue.id)
        .filter(CivicIssue.status == IssueStatus.VERIFIED)
        .label("verified"),
        func.count(CivicIssue.id)
        .filter(CivicIssue.status == IssueStatus.IN_PROGRESS)
        .label("in_progress"),
        func.count(CivicIssue.id)
        .filter(CivicIssue.status == IssueStatus.RESOLVED)
        .label("resolved"),
        func.count(CivicIssue.id)
        .filter(CivicIssue.status == IssueStatus.REJECTED)
        .label("rejected"),
        func.count(CivicIssue.id)
        .filter(
            CivicIssue.assignment_status.in_(
                (AssignmentStatus.UNASSIGNED, AssignmentStatus.NEEDS_MANUAL_REVIEW)
            )
        )
        .label("unassigned"),
        func.count(CivicIssue.id)
        .filter(CivicIssue.severity.in_(_HIGH_SEVERITIES))
        .label("high_critical"),
        func.avg(res_hours_expr).label("avg_resolution_hours"),
        func.avg(pending_hours_expr).label("avg_pending_age_hours"),
    )
    if conditions:
        stmt = stmt.where(*conditions)

    row = db.execute(stmt).mappings().one()
    total = int(row["total"] or 0)
    reported = int(row["reported"] or 0)
    verified = int(row["verified"] or 0)
    in_progress = int(row["in_progress"] or 0)
    resolved = int(row["resolved"] or 0)
    rejected = int(row["rejected"] or 0)
    unassigned = int(row["unassigned"] or 0)
    high_critical = int(row["high_critical"] or 0)
    pending = reported + verified + in_progress

    return {
        "total_complaints": total,
        "reported_complaints": reported,
        "verified_complaints": verified,
        "in_progress_complaints": in_progress,
        "resolved_complaints": resolved,
        "rejected_complaints": rejected,
        "pending_complaints": pending,
        "unassigned_complaints": unassigned,
        "high_critical_complaints": high_critical,
        "resolution_rate": compute_resolution_rate(
            resolved=resolved, total=total, rejected=rejected
        ),
        "avg_resolution_time_hours": round_hours(row["avg_resolution_hours"]),
        "avg_pending_age_hours": round_hours(row["avg_pending_age_hours"]),
    }


def fetch_trends(
    db: Session,
    conditions: list[ColumnElement[bool]],
    *,
    period: AggregationPeriod,
) -> list[dict]:
    """Return sorted UTC time-series buckets for newly created vs resolved complaints."""
    trunc_unit = PERIOD_TO_DATE_TRUNC[period]

    created_bucket = func.date_trunc(trunc_unit, func.timezone("UTC", CivicIssue.created_at))
    created_stmt = (
        select(
            created_bucket.label("bucket"),
            func.count(CivicIssue.id).label("cnt"),
        )
        .group_by(created_bucket)
        .order_by(created_bucket)
    )
    if conditions:
        created_stmt = created_stmt.where(*conditions)

    resolved_bucket = func.date_trunc(trunc_unit, func.timezone("UTC", CivicIssue.resolved_at))
    resolved_stmt = (
        select(
            resolved_bucket.label("bucket"),
            func.count(CivicIssue.id).label("cnt"),
        )
        .where(
            CivicIssue.status == IssueStatus.RESOLVED,
            CivicIssue.resolved_at.is_not(None),
        )
        .group_by(resolved_bucket)
        .order_by(resolved_bucket)
    )
    if conditions:
        resolved_stmt = resolved_stmt.where(*conditions)

    buckets: dict[str, dict[str, int]] = defaultdict(lambda: {"new": 0, "resolved": 0})
    for row in db.execute(created_stmt).all():
        if row[0] is not None:
            buckets[format_period_key(row[0], period)]["new"] = int(row[1] or 0)
    for row in db.execute(resolved_stmt).all():
        if row[0] is not None:
            buckets[format_period_key(row[0], period)]["resolved"] = int(row[1] or 0)

    return [
        {
            "period": key,
            "new_complaints": buckets[key]["new"],
            "resolved_complaints": buckets[key]["resolved"],
        }
        for key in sorted(buckets.keys())
    ]


def fetch_category_distribution(
    db: Session,
    conditions: list[ColumnElement[bool]],
) -> tuple[int, list[dict]]:
    """Return counts and percentages for every active issue category (including zeros)."""
    join_cond = CivicIssue.category_id == IssueCategory.id
    if conditions:
        join_cond = and_(join_cond, *conditions)

    stmt = (
        select(
            IssueCategory.id,
            IssueCategory.name,
            func.count(CivicIssue.id).label("cnt"),
        )
        .select_from(IssueCategory)
        .outerjoin(CivicIssue, join_cond)
        .group_by(IssueCategory.id, IssueCategory.name)
        .order_by(IssueCategory.id)
    )
    rows = db.execute(stmt).all()
    total = sum(int(r[2] or 0) for r in rows)

    items = [
        {
            "category_id": int(r[0]),
            "category_name": str(r[1]),
            "count": int(r[2] or 0),
            "percentage": round((int(r[2] or 0) / total) * 100.0, 2) if total > 0 else 0.0,
        }
        for r in rows
    ]
    return total, items


def fetch_severity_distribution(
    db: Session,
    conditions: list[ColumnElement[bool]],
) -> tuple[int, list[dict], list[dict]]:
    """Return severity counts/percentages and category-vs-severity matrix for heatmaps."""
    sev_stmt = select(
        CivicIssue.severity,
        func.count(CivicIssue.id).label("cnt"),
    ).group_by(CivicIssue.severity)
    if conditions:
        sev_stmt = sev_stmt.where(*conditions)

    counts_map: dict[IssueSeverity, int] = {sev: 0 for sev in _SEVERITY_ORDER}
    for sev, cnt in db.execute(sev_stmt).all():
        counts_map[sev] = int(cnt or 0)
    total = sum(counts_map.values())

    distribution = [
        {
            "severity": sev.value,
            "count": counts_map[sev],
            "percentage": round((counts_map[sev] / total) * 100.0, 2) if total > 0 else 0.0,
        }
        for sev in _SEVERITY_ORDER
    ]

    matrix_stmt = (
        select(
            IssueCategory.name,
            CivicIssue.severity,
            func.count(CivicIssue.id).label("cnt"),
        )
        .select_from(CivicIssue)
        .join(IssueCategory, CivicIssue.category_id == IssueCategory.id)
        .group_by(IssueCategory.name, CivicIssue.severity)
    )
    if conditions:
        matrix_stmt = matrix_stmt.where(*conditions)

    cat_rows = db.scalars(select(IssueCategory.name).order_by(IssueCategory.id)).all()
    matrix_counts: dict[tuple[str, str], int] = defaultdict(int)
    for cat_name, sev, cnt in db.execute(matrix_stmt).all():
        matrix_counts[(str(cat_name), sev.value)] = int(cnt or 0)

    matrix = [
        {
            "category_name": str(cat_name),
            "severity_counts": {
                sev.value: matrix_counts[(str(cat_name), sev.value)]
                for sev in _SEVERITY_ORDER
            },
        }
        for cat_name in cat_rows
    ]
    return total, distribution, matrix


def fetch_status_distribution(
    db: Session,
    conditions: list[ColumnElement[bool]],
) -> list[dict]:
    """Return status counts and percentages for donut visualizations."""
    stmt = select(
        CivicIssue.status,
        func.count(CivicIssue.id).label("cnt"),
    ).group_by(CivicIssue.status)
    if conditions:
        stmt = stmt.where(*conditions)

    counts: dict[IssueStatus, int] = {st: 0 for st in _STATUS_ORDER}
    for st, cnt in db.execute(stmt).all():
        counts[st] = int(cnt or 0)
    total = sum(counts.values())

    return [
        {
            "status": st.value,
            "count": counts[st],
            "percentage": round((counts[st] / total) * 100.0, 2) if total > 0 else 0.0,
        }
        for st in _STATUS_ORDER
    ]


def fetch_department_performance(
    db: Session,
    scope: ResolvedScope,
    conditions: list[ColumnElement[bool]],
    *,
    requested_department_id: UUID | None = None,
) -> list[dict]:
    """Aggregate department-level KPIs strictly within caller's authorized scope."""
    allowed_dept_ids = get_authorized_department_ids(db, scope)
    if allowed_dept_ids is not None and len(allowed_dept_ids) == 0:
        return []

    join_cond = CivicIssue.department_id == GovernmentDepartment.id
    if conditions:
        join_cond = and_(join_cond, *conditions)

    res_hours_expr = case(
        (
            and_(
                CivicIssue.status == IssueStatus.RESOLVED,
                CivicIssue.resolved_at.is_not(None),
                CivicIssue.resolved_at >= CivicIssue.created_at,
            ),
            func.extract("epoch", CivicIssue.resolved_at - CivicIssue.created_at) / 3600.0,
        ),
        else_=None,
    )

    stmt = (
        select(
            GovernmentDepartment.id.label("department_id"),
            GovernmentDepartment.name.label("department_name"),
            GovernmentAuthority.id.label("authority_id"),
            GovernmentAuthority.name.label("authority_name"),
            func.count(CivicIssue.id).label("assigned"),
            func.count(CivicIssue.id)
            .filter(CivicIssue.status.in_(_OPEN_STATUSES))
            .label("pending"),
            func.count(CivicIssue.id)
            .filter(CivicIssue.status == IssueStatus.RESOLVED)
            .label("resolved"),
            func.count(CivicIssue.id)
            .filter(CivicIssue.status == IssueStatus.REJECTED)
            .label("rejected"),
            func.avg(res_hours_expr).label("avg_resolution_hours"),
        )
        .select_from(GovernmentDepartment)
        .join(
            GovernmentAuthority,
            GovernmentDepartment.authority_id == GovernmentAuthority.id,
        )
        .outerjoin(CivicIssue, join_cond)
        .where(GovernmentDepartment.is_active.is_(True))
        .group_by(
            GovernmentDepartment.id,
            GovernmentDepartment.name,
            GovernmentAuthority.id,
            GovernmentAuthority.name,
        )
        .order_by(func.count(CivicIssue.id).desc(), GovernmentDepartment.name.asc())
    )

    if allowed_dept_ids is not None:
        stmt = stmt.where(GovernmentDepartment.id.in_(allowed_dept_ids))
    if requested_department_id is not None:
        stmt = stmt.where(GovernmentDepartment.id == requested_department_id)

    results: list[dict] = []
    for row in db.execute(stmt).mappings().all():
        assigned = int(row["assigned"] or 0)
        resolved = int(row["resolved"] or 0)
        rejected = int(row["rejected"] or 0)
        results.append(
            {
                "department_id": row["department_id"],
                "department_name": str(row["department_name"]),
                "authority_id": row["authority_id"],
                "authority_name": str(row["authority_name"]),
                "assigned_complaints": assigned,
                "pending_complaints": int(row["pending"] or 0),
                "resolved_complaints": resolved,
                "rejected_complaints": rejected,
                "resolution_rate": compute_resolution_rate(
                    resolved=resolved, total=assigned, rejected=rejected
                ),
                "avg_resolution_time_hours": round_hours(row["avg_resolution_hours"]),
                # No SLA deadline column exists on civic_issues; never fabricate overdue counts.
                "overdue_complaints": None,
            }
        )
    return results


def fetch_authority_comparison(
    db: Session,
    scope: ResolvedScope,
    conditions: list[ColumnElement[bool]],
) -> list[dict]:
    """Compare authorities visible to authority admins or platform admins."""
    if not scope.is_platform_admin and not scope.authority_wide_ids:
        return []

    join_cond = CivicIssue.authority_id == GovernmentAuthority.id
    if conditions:
        join_cond = and_(join_cond, *conditions)

    res_hours_expr = case(
        (
            and_(
                CivicIssue.status == IssueStatus.RESOLVED,
                CivicIssue.resolved_at.is_not(None),
                CivicIssue.resolved_at >= CivicIssue.created_at,
            ),
            func.extract("epoch", CivicIssue.resolved_at - CivicIssue.created_at) / 3600.0,
        ),
        else_=None,
    )

    stmt = (
        select(
            GovernmentAuthority.id.label("authority_id"),
            GovernmentAuthority.name.label("authority_name"),
            GovernmentAuthority.authority_type.label("authority_type"),
            func.count(CivicIssue.id).label("total"),
            func.count(CivicIssue.id)
            .filter(CivicIssue.status.in_(_OPEN_STATUSES))
            .label("pending"),
            func.count(CivicIssue.id)
            .filter(CivicIssue.status == IssueStatus.RESOLVED)
            .label("resolved"),
            func.count(CivicIssue.id)
            .filter(CivicIssue.status == IssueStatus.REJECTED)
            .label("rejected"),
            func.avg(res_hours_expr).label("avg_resolution_hours"),
        )
        .select_from(GovernmentAuthority)
        .outerjoin(CivicIssue, join_cond)
        .where(GovernmentAuthority.is_active.is_(True))
        .group_by(
            GovernmentAuthority.id,
            GovernmentAuthority.name,
            GovernmentAuthority.authority_type,
        )
        .order_by(func.count(CivicIssue.id).desc(), GovernmentAuthority.name.asc())
    )
    if not scope.is_platform_admin:
        stmt = stmt.where(GovernmentAuthority.id.in_(scope.authority_wide_ids))

    items: list[dict] = []
    for row in db.execute(stmt).mappings().all():
        total = int(row["total"] or 0)
        resolved = int(row["resolved"] or 0)
        rejected = int(row["rejected"] or 0)
        items.append(
            {
                "authority_id": row["authority_id"],
                "authority_name": str(row["authority_name"]),
                "authority_type": row["authority_type"].value,
                "total_complaints": total,
                "pending_complaints": int(row["pending"] or 0),
                "resolved_complaints": resolved,
                "rejected_complaints": rejected,
                "resolution_rate": compute_resolution_rate(
                    resolved=resolved, total=total, rejected=rejected
                ),
                "avg_resolution_time_hours": round_hours(row["avg_resolution_hours"]),
            }
        )
    return items
