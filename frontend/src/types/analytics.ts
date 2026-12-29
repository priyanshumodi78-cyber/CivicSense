export type AggregationPeriod = 'day' | 'week' | 'month';

export interface AnalyticsFilterParams {
  start_date?: string;
  end_date?: string;
  category_id?: number;
  severity?: string;
  status?: string;
  authority_id?: string;
  department_id?: string;
  jurisdiction_id?: string;
}

export interface AnalyticsOverviewResponse {
  total_complaints: number;
  reported_complaints: number;
  verified_complaints: number;
  in_progress_complaints: number;
  resolved_complaints: number;
  rejected_complaints: number;
  pending_complaints: number;
  unassigned_complaints: number;
  high_critical_complaints: number;
  resolution_rate: number;
  avg_resolution_time_hours: number | null;
  avg_pending_age_hours: number | null;
  start_date: string | null;
  end_date: string | null;
  definitions: Record<string, string>;
}

export interface TrendPoint {
  period: string;
  new_complaints: number;
  resolved_complaints: number;
}

export interface AnalyticsTrendsResponse {
  aggregation_period: AggregationPeriod;
  start_date: string | null;
  end_date: string | null;
  points: TrendPoint[];
}

export interface CategoryMetric {
  category_id: number;
  category_name: string;
  count: number;
  percentage: number;
}

export interface AnalyticsCategoriesResponse {
  total_complaints: number;
  categories: CategoryMetric[];
}

export interface SeverityMetric {
  severity: string;
  count: number;
  percentage: number;
}

export interface CategorySeverityRow {
  category_name: string;
  severity_counts: Record<string, number>;
}

export interface AnalyticsSeverityResponse {
  total_complaints: number;
  distribution: SeverityMetric[];
  category_severity_matrix: CategorySeverityRow[];
}

export interface StatusMetric {
  status: string;
  count: number;
  percentage: number;
}

export interface DepartmentPerformance {
  department_id: string;
  department_name: string;
  authority_id: string;
  authority_name: string;
  assigned_complaints: number;
  pending_complaints: number;
  resolved_complaints: number;
  rejected_complaints: number;
  resolution_rate: number;
  avg_resolution_time_hours: number | null;
  overdue_complaints: number | null;
}

export interface AuthorityComparison {
  authority_id: string;
  authority_name: string;
  authority_type: string;
  total_complaints: number;
  pending_complaints: number;
  resolved_complaints: number;
  rejected_complaints: number;
  resolution_rate: number;
  avg_resolution_time_hours: number | null;
}

export interface AnalyticsDepartmentsResponse {
  departments: DepartmentPerformance[];
  authority_comparison: AuthorityComparison[];
  overdue_note: string;
}

export interface GeographicCell {
  cell_id: string;
  latitude: number;
  longitude: number;
  total_count: number;
  resolved_count: number;
  pending_count: number;
  high_critical_count: number;
  dominant_category: string | null;
  category_counts: Record<string, number>;
  severity_counts: Record<string, number>;
}

export interface AnalyticsGeographicResponse {
  grid_size_degrees: number;
  total_cells: number;
  cells: GeographicCell[];
}

export interface HotspotCluster {
  cluster_id: number;
  latitude: number;
  longitude: number;
  complaint_count: number;
  pending_count: number;
  resolved_count: number;
  high_critical_count: number;
  radius_meters: number;
  dominant_category: string | null;
  category_counts: Record<string, number>;
}

export interface AnalyticsHotspotsResponse {
  method: string;
  eps_meters: number;
  min_points: number;
  total_hotspots: number;
  hotspots: HotspotCluster[];
}

export interface CitizenAnalyticsResponse {
  total_complaints: number;
  pending_complaints: number;
  in_progress_complaints: number;
  resolved_complaints: number;
  rejected_complaints: number;
  resolution_rate: number;
  aggregation_period: AggregationPeriod;
  trends: TrendPoint[];
  categories: CategoryMetric[];
  statuses: StatusMetric[];
}
