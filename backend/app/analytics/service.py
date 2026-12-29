"""Service orchestrator combining RBAC scope, SQL aggregations, and PostGIS queries."""

from dataclasses import replace
from datetime import date

from sqlalchemy.orm import Session

from app.analytics.aggregations import (
    fetch_authority_comparison,
    fetch_category_distribution,
    fetch_department_performance,
    fetch_overview_kpis,
    fetch_severity_distribution,
    fetch_status_distribution,
    fetch_trends,
)
from app.analytics.geographic import fetch_geographic_distribution, fetch_hotspots
from app.analytics.metrics import AggregationPeriod, KPI_DEFINITIONS
from app.analytics.queries import (
    AnalyticsFilters,
    build_citizen_conditions,
    build_government_conditions,
    resolve_government_scope,
    validate_date_range,
)
from app.models.user import User
from app.schemas.analytics import (
    AnalyticsCategoriesResponse,
    AnalyticsDepartmentsResponse,
    AnalyticsGeographicResponse,
    AnalyticsHotspotsResponse,
    AnalyticsOverviewResponse,
    AnalyticsSeverityResponse,
    AnalyticsTrendsResponse,
    AuthorityComparisonResponse,
    CategoryMetricResponse,
    CategorySeverityRowResponse,
    CitizenAnalyticsResponse,
    DepartmentPerformanceResponse,
    GeographicCellResponse,
    HotspotClusterResponse,
    SeverityMetricResponse,
    StatusMetricResponse,
    TrendPointResponse,
)


def get_overview_analytics(
    db: Session,
    *,
    user: User,
    filters: AnalyticsFilters,
) -> AnalyticsOverviewResponse:
    scope = resolve_government_scope(db, user)
    start_d, end_d = validate_date_range(filters.start_date, filters.end_date)
    effective = replace(filters, start_date=start_d, end_date=end_d)
    conditions = build_government_conditions(db, scope, effective)
    data = fetch_overview_kpis(db, conditions)
    return AnalyticsOverviewResponse(
        total_complaints=data["total_complaints"],
        reported_complaints=data["reported_complaints"],
        verified_complaints=data["verified_complaints"],
        in_progress_complaints=data["in_progress_complaints"],
        resolved_complaints=data["resolved_complaints"],
        rejected_complaints=data["rejected_complaints"],
        pending_complaints=data["pending_complaints"],
        unassigned_complaints=data["unassigned_complaints"],
        high_critical_complaints=data["high_critical_complaints"],
        resolution_rate=data["resolution_rate"],
        avg_resolution_time_hours=data["avg_resolution_time_hours"],
        avg_pending_age_hours=data["avg_pending_age_hours"],
        start_date=start_d,
        end_date=end_d,
        definitions=KPI_DEFINITIONS,
    )


def get_trends_analytics(
    db: Session,
    *,
    user: User,
    filters: AnalyticsFilters,
    period: AggregationPeriod,
) -> AnalyticsTrendsResponse:
    scope = resolve_government_scope(db, user)
    start_d, end_d = validate_date_range(filters.start_date, filters.end_date)
    effective = replace(filters, start_date=start_d, end_date=end_d)
    conditions = build_government_conditions(db, scope, effective)
    points = fetch_trends(db, conditions, period=period)
    return AnalyticsTrendsResponse(
        aggregation_period=period,
        start_date=start_d,
        end_date=end_d,
        points=[TrendPointResponse.model_validate(p) for p in points],
    )


def get_categories_analytics(
    db: Session,
    *,
    user: User,
    filters: AnalyticsFilters,
) -> AnalyticsCategoriesResponse:
    scope = resolve_government_scope(db, user)
    conditions = build_government_conditions(db, scope, filters)
    total, items = fetch_category_distribution(db, conditions)
    return AnalyticsCategoriesResponse(
        total_complaints=total,
        categories=[CategoryMetricResponse.model_validate(item) for item in items],
    )


def get_severity_analytics(
    db: Session,
    *,
    user: User,
    filters: AnalyticsFilters,
) -> AnalyticsSeverityResponse:
    scope = resolve_government_scope(db, user)
    conditions = build_government_conditions(db, scope, filters)
    total, dist, matrix = fetch_severity_distribution(db, conditions)
    return AnalyticsSeverityResponse(
        total_complaints=total,
        distribution=[SeverityMetricResponse.model_validate(d) for d in dist],
        category_severity_matrix=[
            CategorySeverityRowResponse.model_validate(row) for row in matrix
        ],
    )


def get_departments_analytics(
    db: Session,
    *,
    user: User,
    filters: AnalyticsFilters,
) -> AnalyticsDepartmentsResponse:
    scope = resolve_government_scope(db, user)
    conditions = build_government_conditions(db, scope, filters)
    depts = fetch_department_performance(
        db,
        scope,
        conditions,
        requested_department_id=filters.department_id,
    )
    authorities = fetch_authority_comparison(db, scope, conditions)
    return AnalyticsDepartmentsResponse(
        departments=[DepartmentPerformanceResponse.model_validate(d) for d in depts],
        authority_comparison=[
            AuthorityComparisonResponse.model_validate(a) for a in authorities
        ],
    )


def get_geographic_analytics(
    db: Session,
    *,
    user: User,
    filters: AnalyticsFilters,
    grid_size_degrees: float,
) -> AnalyticsGeographicResponse:
    scope = resolve_government_scope(db, user)
    conditions = build_government_conditions(db, scope, filters)
    cells = fetch_geographic_distribution(
        db,
        conditions,
        grid_size_degrees=grid_size_degrees,
    )
    return AnalyticsGeographicResponse(
        grid_size_degrees=grid_size_degrees,
        total_cells=len(cells),
        cells=[GeographicCellResponse.model_validate(c) for c in cells],
    )


def get_hotspots_analytics(
    db: Session,
    *,
    user: User,
    filters: AnalyticsFilters,
    eps_meters: float,
    min_points: int,
) -> AnalyticsHotspotsResponse:
    scope = resolve_government_scope(db, user)
    conditions = build_government_conditions(db, scope, filters)
    hotspots = fetch_hotspots(
        db,
        conditions,
        eps_meters=eps_meters,
        min_points=min_points,
    )
    return AnalyticsHotspotsResponse(
        eps_meters=eps_meters,
        min_points=min_points,
        total_hotspots=len(hotspots),
        hotspots=[HotspotClusterResponse.model_validate(h) for h in hotspots],
    )


def get_citizen_analytics(
    db: Session,
    *,
    user: User,
    start_date: date | None,
    end_date: date | None,
    period: AggregationPeriod,
) -> CitizenAnalyticsResponse:
    conditions = build_citizen_conditions(
        citizen_id=user.id,
        start_date=start_date,
        end_date=end_date,
    )
    kpis = fetch_overview_kpis(db, conditions)
    trends = fetch_trends(db, conditions, period=period)
    _, categories = fetch_category_distribution(db, conditions)
    statuses = fetch_status_distribution(db, conditions)
    return CitizenAnalyticsResponse(
        total_complaints=kpis["total_complaints"],
        pending_complaints=kpis["pending_complaints"],
        in_progress_complaints=kpis["in_progress_complaints"],
        resolved_complaints=kpis["resolved_complaints"],
        rejected_complaints=kpis["rejected_complaints"],
        resolution_rate=kpis["resolution_rate"],
        aggregation_period=period,
        trends=[TrendPointResponse.model_validate(t) for t in trends],
        categories=[CategoryMetricResponse.model_validate(c) for c in categories],
        statuses=[StatusMetricResponse.model_validate(s) for s in statuses],
    )
