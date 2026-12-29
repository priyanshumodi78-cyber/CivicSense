import { apiClient } from '@/api/client';
import type {
  AggregationPeriod,
  AnalyticsCategoriesResponse,
  AnalyticsDepartmentsResponse,
  AnalyticsFilterParams,
  AnalyticsGeographicResponse,
  AnalyticsHotspotsResponse,
  AnalyticsOverviewResponse,
  AnalyticsSeverityResponse,
  AnalyticsTrendsResponse,
  CitizenAnalyticsResponse,
} from '@/types/analytics';

function cleanParams(params: Record<string, string | number | undefined>) {
  const cleaned: Record<string, string | number> = {};
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') {
      cleaned[key] = value;
    }
  }
  return cleaned;
}

export const analyticsApi = {
  async getOverview(filters: AnalyticsFilterParams = {}): Promise<AnalyticsOverviewResponse> {
    const { data } = await apiClient.get<AnalyticsOverviewResponse>('/analytics/overview', {
      params: cleanParams({ ...filters }),
    });
    return data;
  },

  async getTrends(
    filters: AnalyticsFilterParams = {},
    aggregation_period: AggregationPeriod = 'week',
  ): Promise<AnalyticsTrendsResponse> {
    const { data } = await apiClient.get<AnalyticsTrendsResponse>('/analytics/trends', {
      params: cleanParams({ ...filters, aggregation_period }),
    });
    return data;
  },

  async getCategories(filters: AnalyticsFilterParams = {}): Promise<AnalyticsCategoriesResponse> {
    const { data } = await apiClient.get<AnalyticsCategoriesResponse>('/analytics/categories', {
      params: cleanParams({ ...filters }),
    });
    return data;
  },

  async getSeverity(filters: AnalyticsFilterParams = {}): Promise<AnalyticsSeverityResponse> {
    const { data } = await apiClient.get<AnalyticsSeverityResponse>('/analytics/severity', {
      params: cleanParams({ ...filters }),
    });
    return data;
  },

  async getDepartments(filters: AnalyticsFilterParams = {}): Promise<AnalyticsDepartmentsResponse> {
    const { data } = await apiClient.get<AnalyticsDepartmentsResponse>('/analytics/departments', {
      params: cleanParams({ ...filters }),
    });
    return data;
  },

  async getGeographicDistribution(
    filters: AnalyticsFilterParams = {},
    grid_size_degrees = 0.01,
  ): Promise<AnalyticsGeographicResponse> {
    const { data } = await apiClient.get<AnalyticsGeographicResponse>(
      '/analytics/geographic-distribution',
      { params: cleanParams({ ...filters, grid_size_degrees }) },
    );
    return data;
  },

  async getHotspots(
    filters: AnalyticsFilterParams = {},
    eps_meters = 500,
    min_points = 2,
  ): Promise<AnalyticsHotspotsResponse> {
    const { data } = await apiClient.get<AnalyticsHotspotsResponse>('/analytics/hotspots', {
      params: cleanParams({ ...filters, eps_meters, min_points }),
    });
    return data;
  },

  async getCitizenMe(params: {
    start_date?: string;
    end_date?: string;
    aggregation_period?: AggregationPeriod;
  } = {}): Promise<CitizenAnalyticsResponse> {
    const { data } = await apiClient.get<CitizenAnalyticsResponse>('/analytics/citizen/me', {
      params: cleanParams(params),
    });
    return data;
  },
};
