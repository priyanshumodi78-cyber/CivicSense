"""Versioned Analytics & Visualization REST API endpoints (/api/v1/analytics/*)."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.analytics import service as analytics_service
from app.analytics.metrics import AggregationPeriod
from app.analytics.queries import AnalyticsFilters
from app.api.v1.deps import get_current_user, require_government_user
from app.core.rate_limit import rate_limit_by_user
from app.database.session import get_db
from app.models.enums import IssueSeverity, IssueStatus
from app.models.user import User
from app.schemas.analytics import (
    AnalyticsCategoriesResponse,
    AnalyticsDepartmentsResponse,
    AnalyticsGeographicResponse,
    AnalyticsHotspotsResponse,
    AnalyticsOverviewResponse,
    AnalyticsSeverityResponse,
    AnalyticsTrendsResponse,
    CitizenAnalyticsResponse,
)

router = APIRouter(prefix="/analytics", tags=["Analytics & Intelligence"])

_analytics_rate_limit = rate_limit_by_user(
    scope="analytics",
    max_requests_attr="RATE_LIMIT_ANALYTICS_MAX",
    window_seconds_attr="RATE_LIMIT_ANALYTICS_WINDOW_SECONDS",
    user_dependency=get_current_user,
)


def _common_filters(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    category_id: int | None = Query(default=None, ge=1, le=32767),
    severity: IssueSeverity | None = Query(default=None),
    status: IssueStatus | None = Query(default=None),
    authority_id: UUID | None = Query(default=None),
    department_id: UUID | None = Query(default=None),
    jurisdiction_id: UUID | None = Query(default=None),
) -> AnalyticsFilters:
    return AnalyticsFilters(
        start_date=start_date,
        end_date=end_date,
        category_id=category_id,
        severity=severity,
        status=status,
        authority_id=authority_id,
        department_id=department_id,
        jurisdiction_id=jurisdiction_id,
    )


@router.get(
    "/overview",
    response_model=AnalyticsOverviewResponse,
    summary="Scoped government KPI overview",
    dependencies=[Depends(_analytics_rate_limit)],
)
def analytics_overview(
    filters: AnalyticsFilters = Depends(_common_filters),
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> AnalyticsOverviewResponse:
    return analytics_service.get_overview_analytics(db, user=current_user, filters=filters)


@router.get(
    "/trends",
    response_model=AnalyticsTrendsResponse,
    summary="New vs resolved complaint trend time series",
    dependencies=[Depends(_analytics_rate_limit)],
)
def analytics_trends(
    aggregation_period: AggregationPeriod = Query(default="week"),
    filters: AnalyticsFilters = Depends(_common_filters),
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> AnalyticsTrendsResponse:
    return analytics_service.get_trends_analytics(
        db, user=current_user, filters=filters, period=aggregation_period
    )


@router.get(
    "/categories",
    response_model=AnalyticsCategoriesResponse,
    summary="Category-wise complaint distribution",
    dependencies=[Depends(_analytics_rate_limit)],
)
def analytics_categories(
    filters: AnalyticsFilters = Depends(_common_filters),
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> AnalyticsCategoriesResponse:
    return analytics_service.get_categories_analytics(db, user=current_user, filters=filters)


@router.get(
    "/severity",
    response_model=AnalyticsSeverityResponse,
    summary="Severity distribution and category-vs-severity matrix",
    dependencies=[Depends(_analytics_rate_limit)],
)
def analytics_severity(
    filters: AnalyticsFilters = Depends(_common_filters),
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> AnalyticsSeverityResponse:
    return analytics_service.get_severity_analytics(db, user=current_user, filters=filters)


@router.get(
    "/departments",
    response_model=AnalyticsDepartmentsResponse,
    summary="Scoped department performance & authority comparison",
    dependencies=[Depends(_analytics_rate_limit)],
)
def analytics_departments(
    filters: AnalyticsFilters = Depends(_common_filters),
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> AnalyticsDepartmentsResponse:
    return analytics_service.get_departments_analytics(db, user=current_user, filters=filters)


@router.get(
    "/geographic-distribution",
    response_model=AnalyticsGeographicResponse,
    summary="PostGIS ST_SnapToGrid geographic complaint density",
    dependencies=[Depends(_analytics_rate_limit)],
)
def analytics_geographic_distribution(
    grid_size_degrees: float = Query(default=0.01, ge=0.001, le=1.0),
    filters: AnalyticsFilters = Depends(_common_filters),
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> AnalyticsGeographicResponse:
    return analytics_service.get_geographic_analytics(
        db,
        user=current_user,
        filters=filters,
        grid_size_degrees=grid_size_degrees,
    )


@router.get(
    "/hotspots",
    response_model=AnalyticsHotspotsResponse,
    summary="PostGIS ST_ClusterDBSCAN hotspot detection",
    dependencies=[Depends(_analytics_rate_limit)],
)
def analytics_hotspots(
    eps_meters: float = Query(default=500.0, ge=50.0, le=10000.0),
    min_points: int = Query(default=2, ge=2, le=50),
    filters: AnalyticsFilters = Depends(_common_filters),
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> AnalyticsHotspotsResponse:
    return analytics_service.get_hotspots_analytics(
        db,
        user=current_user,
        filters=filters,
        eps_meters=eps_meters,
        min_points=min_points,
    )


@router.get(
    "/citizen/me",
    response_model=CitizenAnalyticsResponse,
    summary="Personal complaint analytics for authenticated citizen",
    dependencies=[Depends(_analytics_rate_limit)],
)
def analytics_citizen_me(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    aggregation_period: AggregationPeriod = Query(default="month"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CitizenAnalyticsResponse:
    return analytics_service.get_citizen_analytics(
        db,
        user=current_user,
        start_date=start_date,
        end_date=end_date,
        period=aggregation_period,
    )
