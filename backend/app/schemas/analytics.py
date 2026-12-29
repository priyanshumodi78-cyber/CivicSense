"""Pydantic v2 response schemas for Phase 5 Analytics & Intelligence APIs."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel, Field


class AnalyticsOverviewResponse(BaseModel):
    total_complaints: int
    reported_complaints: int
    verified_complaints: int
    in_progress_complaints: int
    resolved_complaints: int
    rejected_complaints: int
    pending_complaints: int
    unassigned_complaints: int
    high_critical_complaints: int
    resolution_rate: float
    avg_resolution_time_hours: float | None = None
    avg_pending_age_hours: float | None = None
    start_date: date | None = None
    end_date: date | None = None
    definitions: dict[str, str] = Field(default_factory=dict)


class TrendPointResponse(BaseModel):
    period: str
    new_complaints: int
    resolved_complaints: int


class AnalyticsTrendsResponse(BaseModel):
    aggregation_period: str
    start_date: date | None = None
    end_date: date | None = None
    points: list[TrendPointResponse]


class CategoryMetricResponse(BaseModel):
    category_id: int
    category_name: str
    count: int
    percentage: float


class AnalyticsCategoriesResponse(BaseModel):
    total_complaints: int
    categories: list[CategoryMetricResponse]


class SeverityMetricResponse(BaseModel):
    severity: str
    count: int
    percentage: float


class CategorySeverityRowResponse(BaseModel):
    category_name: str
    severity_counts: dict[str, int]


class AnalyticsSeverityResponse(BaseModel):
    total_complaints: int
    distribution: list[SeverityMetricResponse]
    category_severity_matrix: list[CategorySeverityRowResponse]


class StatusMetricResponse(BaseModel):
    status: str
    count: int
    percentage: float


class DepartmentPerformanceResponse(BaseModel):
    department_id: UUID
    department_name: str
    authority_id: UUID
    authority_name: str
    assigned_complaints: int
    pending_complaints: int
    resolved_complaints: int
    rejected_complaints: int
    resolution_rate: float
    avg_resolution_time_hours: float | None = None
    overdue_complaints: int | None = None


class AuthorityComparisonResponse(BaseModel):
    authority_id: UUID
    authority_name: str
    authority_type: str
    total_complaints: int
    pending_complaints: int
    resolved_complaints: int
    rejected_complaints: int
    resolution_rate: float
    avg_resolution_time_hours: float | None = None


class AnalyticsDepartmentsResponse(BaseModel):
    departments: list[DepartmentPerformanceResponse]
    authority_comparison: list[AuthorityComparisonResponse] = Field(default_factory=list)
    overdue_note: str = (
        "Overdue counts are null because civic_issues has no SLA deadline column."
    )


class GeographicCellResponse(BaseModel):
    cell_id: str
    latitude: float
    longitude: float
    total_count: int
    resolved_count: int
    pending_count: int
    high_critical_count: int
    dominant_category: str | None = None
    category_counts: dict[str, int] = Field(default_factory=dict)
    severity_counts: dict[str, int] = Field(default_factory=dict)


class AnalyticsGeographicResponse(BaseModel):
    grid_size_degrees: float
    total_cells: int
    cells: list[GeographicCellResponse]


class HotspotClusterResponse(BaseModel):
    cluster_id: int
    latitude: float
    longitude: float
    complaint_count: int
    pending_count: int
    resolved_count: int
    high_critical_count: int
    radius_meters: float
    dominant_category: str | None = None
    category_counts: dict[str, int] = Field(default_factory=dict)


class AnalyticsHotspotsResponse(BaseModel):
    method: str = "PostGIS ST_ClusterDBSCAN (EPSG:3857)"
    eps_meters: float
    min_points: int
    total_hotspots: int
    hotspots: list[HotspotClusterResponse]


class CitizenAnalyticsResponse(BaseModel):
    total_complaints: int
    pending_complaints: int
    in_progress_complaints: int
    resolved_complaints: int
    rejected_complaints: int
    resolution_rate: float
    aggregation_period: str
    trends: list[TrendPointResponse]
    categories: list[CategoryMetricResponse]
    statuses: list[StatusMetricResponse]
