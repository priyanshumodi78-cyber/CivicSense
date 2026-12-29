import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ClipboardList,
  Clock,
  Filter,
  Inbox,
  Layers,
  MapPin,
  Percent,
  RotateCcw,
  ShieldCheck,
  Timer,
  Wrench,
  XCircle,
} from 'lucide-react';

import { analyticsApi } from '@/api/analytics';
import { categoriesApi, governmentApi } from '@/api/services';
import { LazyPlotlyChart } from '@/components/charts/LazyPlotlyChart';
import {
  AssignmentBadge,
  EmptyState,
  LoadingSkeleton,
  StatCard,
  StatusBadge,
} from '@/components/common/UI';
import { LazyAnalyticsHotspotMap } from '@/components/map/LazyMaps';
import { useAuth } from '@/context/AuthContext';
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
} from '@/types/analytics';
import type { CivicIssue, IssueCategory } from '@/types/api';
import { formatDate, ROLE_LABELS } from '@/utils/formatters';

function formatHours(hours: number | null | undefined): string {
  if (hours === null || hours === undefined) return '—';
  if (hours < 24) return `${hours.toFixed(1)}h`;
  return `${(hours / 24).toFixed(1)}d`;
}

export function GovernmentDashboardPage() {
  const { user } = useAuth();
  const [categoriesList, setCategoriesList] = useState<IssueCategory[]>([]);
  const [filters, setFilters] = useState<AnalyticsFilterParams>({});
  const [period, setPeriod] = useState<AggregationPeriod>('week');
  const [mapMode, setMapMode] = useState<'density' | 'hotspots'>('density');

  const [overview, setOverview] = useState<AnalyticsOverviewResponse | null>(null);
  const [trends, setTrends] = useState<AnalyticsTrendsResponse | null>(null);
  const [categories, setCategories] = useState<AnalyticsCategoriesResponse | null>(null);
  const [severity, setSeverity] = useState<AnalyticsSeverityResponse | null>(null);
  const [departments, setDepartments] = useState<AnalyticsDepartmentsResponse | null>(null);
  const [geo, setGeo] = useState<AnalyticsGeographicResponse | null>(null);
  const [hotspots, setHotspots] = useState<AnalyticsHotspotsResponse | null>(null);
  const [recent, setRecent] = useState<CivicIssue[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void categoriesApi
      .list()
      .then(setCategoriesList)
      .catch(() => {});
  }, []);

  useEffect(() => {
    let active = true;
    void (async () => {
      setLoading(true);
      setError(null);
      try {
        const [ov, tr, cat, sev, dept, g, hs, queue] = await Promise.all([
          analyticsApi.getOverview(filters),
          analyticsApi.getTrends(filters, period),
          analyticsApi.getCategories(filters),
          analyticsApi.getSeverity(filters),
          analyticsApi.getDepartments(filters),
          analyticsApi.getGeographicDistribution(filters, 0.01),
          analyticsApi.getHotspots(filters, 500, 2),
          governmentApi.listAssignments({ page: 1, page_size: 6 }),
        ]);
        if (!active) return;
        setOverview(ov);
        setTrends(tr);
        setCategories(cat);
        setSeverity(sev);
        setDepartments(dept);
        setGeo(g);
        setHotspots(hs);
        setRecent(queue.items);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'Unable to load government analytics.');
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [filters, period]);

  const hasData = (overview?.total_complaints ?? 0) > 0;

  const trendChartData = useMemo(() => {
    if (!trends || trends.points.length === 0) return [];
    return [
      {
        x: trends.points.map((p) => p.period),
        y: trends.points.map((p) => p.new_complaints),
        type: 'scatter' as const,
        mode: 'lines+markers' as const,
        name: 'New Complaints',
        line: { color: '#0f1d35', width: 2.5 },
        marker: { size: 6 },
      },
      {
        x: trends.points.map((p) => p.period),
        y: trends.points.map((p) => p.resolved_complaints),
        type: 'scatter' as const,
        mode: 'lines+markers' as const,
        name: 'Resolved',
        line: { color: '#0d9488', width: 2.5 },
        marker: { size: 6 },
      },
    ];
  }, [trends]);

  const statusDonutData = useMemo(() => {
    if (!overview || overview.total_complaints === 0) return [];
    const pairs: Array<[string, number, string]> = [
      ['Reported', overview.reported_complaints, '#f59e0b'],
      ['Verified', overview.verified_complaints, '#0284c7'],
      ['In Progress', overview.in_progress_complaints, '#2563eb'],
      ['Resolved', overview.resolved_complaints, '#059669'],
      ['Rejected', overview.rejected_complaints, '#e11d48'],
    ].filter((entry) => (entry[1] as number) > 0) as Array<[string, number, string]>;
    return [
      {
        labels: pairs.map((p) => p[0]),
        values: pairs.map((p) => p[1]),
        type: 'pie' as const,
        hole: 0.56,
        marker: { colors: pairs.map((p) => p[2]) },
        textinfo: 'percent' as const,
        hovertemplate: '%{label}: %{value} (%{percent})<extra></extra>',
      },
    ];
  }, [overview]);

  const categoryBarData = useMemo(() => {
    if (!categories || categories.total_complaints === 0) return [];
    return [
      {
        x: categories.categories.map((c) => c.category_name),
        y: categories.categories.map((c) => c.count),
        text: categories.categories.map((c) => `${c.percentage}%`),
        type: 'bar' as const,
        marker: { color: '#0284c7' },
        hovertemplate: '%{x}: %{y} (%{text})<extra></extra>',
      },
    ];
  }, [categories]);

  const severityBarData = useMemo(() => {
    if (!severity || severity.total_complaints === 0) return [];
    const colorMap: Record<string, string> = {
      low: '#64748b',
      medium: '#f59e0b',
      high: '#ea580c',
      critical: '#e11d48',
    };
    return [
      {
        x: severity.distribution.map((s) => s.severity.toUpperCase()),
        y: severity.distribution.map((s) => s.count),
        text: severity.distribution.map((s) => `${s.percentage}%`),
        type: 'bar' as const,
        marker: { color: severity.distribution.map((s) => colorMap[s.severity] || '#64748b') },
        hovertemplate: '%{x}: %{y} (%{text})<extra></extra>',
      },
    ];
  }, [severity]);

  const heatmapData = useMemo(() => {
    if (!severity || severity.total_complaints === 0) return [];
    const sevLabels = ['low', 'medium', 'high', 'critical'];
    return [
      {
        x: sevLabels.map((s) => s.toUpperCase()),
        y: severity.category_severity_matrix.map((row) => row.category_name),
        z: severity.category_severity_matrix.map((row) =>
          sevLabels.map((s) => row.severity_counts[s] ?? 0),
        ),
        type: 'heatmap' as const,
        colorscale: [
          [0, '#f8fafc'],
          [0.35, '#bae6fd'],
          [0.7, '#0284c7'],
          [1, '#0f1d35'],
        ] as Array<[number, string]>,
        hovertemplate: '%{y} · %{x}: %{z}<extra></extra>',
      },
    ];
  }, [severity]);

  const departmentChartData = useMemo(() => {
    const items = departments?.departments ?? [];
    if (items.length === 0) return [];
    const labels = items.map((d) => d.department_name);
    return [
      {
        y: labels,
        x: items.map((d) => d.assigned_complaints),
        name: 'Assigned',
        type: 'bar' as const,
        orientation: 'h' as const,
        marker: { color: '#0f1d35' },
      },
      {
        y: labels,
        x: items.map((d) => d.resolved_complaints),
        name: 'Resolved',
        type: 'bar' as const,
        orientation: 'h' as const,
        marker: { color: '#0d9488' },
      },
    ];
  }, [departments]);

  const mapItems = useMemo(() => {
    if (mapMode === 'hotspots') {
      return (hotspots?.hotspots ?? []).map((h) => ({
        id: `cluster-${h.cluster_id}`,
        latitude: h.latitude,
        longitude: h.longitude,
        count: h.complaint_count,
        pendingCount: h.pending_count,
        resolvedCount: h.resolved_count,
        highCriticalCount: h.high_critical_count,
        radiusMeters: h.radius_meters,
        dominantCategory: h.dominant_category,
        title: `Hotspot Cluster #${h.cluster_id + 1}`,
      }));
    }
    return (geo?.cells ?? []).map((c) => ({
      id: c.cell_id,
      latitude: c.latitude,
      longitude: c.longitude,
      count: c.total_count,
      pendingCount: c.pending_count,
      resolvedCount: c.resolved_count,
      highCriticalCount: c.high_critical_count,
      dominantCategory: c.dominant_category,
      title: `Grid Cell (${c.latitude.toFixed(3)}, ${c.longitude.toFixed(3)})`,
    }));
  }, [geo, hotspots, mapMode]);

  const resetFilters = () => {
    setFilters({});
    setPeriod('week');
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-navy-900">
            Analytics & Operations Intelligence
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            SQL & PostGIS aggregated metrics scoped for {user?.full_name} (
            {user ? ROLE_LABELS[user.role] : ''}).
          </p>
        </div>
        <Link
          to="/government/complaints"
          className="inline-flex items-center gap-2 rounded-xl bg-navy-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-navy-800"
        >
          <ClipboardList className="h-4 w-4" />
          Manage Assigned Queue
        </Link>
      </div>

      {/* Filters */}
      <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <Filter className="h-3.5 w-3.5" />
            Filters
          </div>
          <label className="text-xs text-slate-600">
            Start Date
            <input
              type="date"
              value={filters.start_date ?? ''}
              onChange={(e) =>
                setFilters((prev) => ({ ...prev, start_date: e.target.value || undefined }))
              }
              className="mt-1 block rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
          </label>
          <label className="text-xs text-slate-600">
            End Date
            <input
              type="date"
              value={filters.end_date ?? ''}
              onChange={(e) =>
                setFilters((prev) => ({ ...prev, end_date: e.target.value || undefined }))
              }
              className="mt-1 block rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
          </label>
          <label className="text-xs text-slate-600">
            Trend Period
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value as AggregationPeriod)}
              className="mt-1 block rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="day">Daily</option>
              <option value="week">Weekly</option>
              <option value="month">Monthly</option>
            </select>
          </label>
          <label className="text-xs text-slate-600">
            Category
            <select
              value={filters.category_id ?? ''}
              onChange={(e) =>
                setFilters((prev) => ({
                  ...prev,
                  category_id: e.target.value ? Number(e.target.value) : undefined,
                }))
              }
              className="mt-1 block rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="">All categories</option>
              {categoriesList.map((cat) => (
                <option key={cat.id} value={cat.id}>
                  {cat.name}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs text-slate-600">
            Severity
            <select
              value={filters.severity ?? ''}
              onChange={(e) =>
                setFilters((prev) => ({ ...prev, severity: e.target.value || undefined }))
              }
              className="mt-1 block rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="">All</option>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
          </label>
          <label className="text-xs text-slate-600">
            Status
            <select
              value={filters.status ?? ''}
              onChange={(e) =>
                setFilters((prev) => ({ ...prev, status: e.target.value || undefined }))
              }
              className="mt-1 block rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="">All</option>
              <option value="reported">Reported</option>
              <option value="verified">Verified</option>
              <option value="in_progress">In Progress</option>
              <option value="resolved">Resolved</option>
              <option value="rejected">Rejected</option>
            </select>
          </label>
          <button
            type="button"
            onClick={resetFilters}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset
          </button>
        </div>
      </section>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {/* KPI Strip */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <StatCard
          label="Total Complaints"
          value={overview?.total_complaints ?? 0}
          icon={<Inbox className="h-5 w-5" />}
          tone="navy"
        />
        <StatCard
          label="Newly Reported"
          value={overview?.reported_complaints ?? 0}
          icon={<Clock className="h-5 w-5" />}
          tone="amber"
        />
        <StatCard
          label="Verified"
          value={overview?.verified_complaints ?? 0}
          icon={<ShieldCheck className="h-5 w-5" />}
          tone="blue"
        />
        <StatCard
          label="In Progress"
          value={overview?.in_progress_complaints ?? 0}
          icon={<Wrench className="h-5 w-5" />}
          tone="blue"
        />
        <StatCard
          label="Resolved"
          value={overview?.resolved_complaints ?? 0}
          icon={<CheckCircle2 className="h-5 w-5" />}
          tone="emerald"
        />
        <StatCard
          label="Rejected"
          value={overview?.rejected_complaints ?? 0}
          icon={<XCircle className="h-5 w-5" />}
          tone="rose"
        />
        <StatCard
          label="Unassigned"
          value={overview?.unassigned_complaints ?? 0}
          icon={<Layers className="h-5 w-5" />}
          tone="amber"
        />
        <StatCard
          label="High / Critical"
          value={overview?.high_critical_complaints ?? 0}
          icon={<AlertTriangle className="h-5 w-5" />}
          tone="rose"
        />
        <StatCard
          label="Resolution Rate"
          value={`${overview?.resolution_rate ?? 0}%`}
          icon={<Percent className="h-5 w-5" />}
          tone="emerald"
        />
        <StatCard
          label="Avg Resolution Time"
          value={formatHours(overview?.avg_resolution_time_hours)}
          icon={<Timer className="h-5 w-5" />}
          tone="navy"
        />
      </div>

      {!loading && !hasData && (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-slate-50 px-6 py-5 text-sm text-slate-600">
          No complaints exist in your authorized scope for the selected filters. All metrics reflect
          live PostgreSQL data with zero fabricated records.
        </div>
      )}

      {/* Trends & Status Donut */}
      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm lg:col-span-2">
          <h2 className="text-base font-semibold text-navy-900">Complaint Trends</h2>
          <p className="mb-3 text-xs text-slate-500">
            New vs resolved complaints aggregated by {period} (UTC).
          </p>
          {loading ? (
            <LoadingSkeleton rows={4} />
          ) : trendChartData.length === 0 ? (
            <div className="flex h-64 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50 text-sm text-slate-500">
              No trend points available for the selected range.
            </div>
          ) : (
            <LazyPlotlyChart
              data={trendChartData}
              height={280}
              ariaLabel="New versus resolved complaint trends line chart"
              layout={{
                legend: { orientation: 'h', y: 1.15 },
                yaxis: { rangemode: 'tozero', dtick: 1, gridcolor: '#f1f5f9' },
              }}
            />
          )}
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-base font-semibold text-navy-900">Status Distribution</h2>
          <p className="mb-3 text-xs text-slate-500">
            Avg pending age: {formatHours(overview?.avg_pending_age_hours)}
          </p>
          {loading ? (
            <LoadingSkeleton rows={4} />
          ) : statusDonutData.length === 0 ? (
            <div className="flex h-64 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50 text-sm text-slate-500">
              No status records available.
            </div>
          ) : (
            <LazyPlotlyChart
              data={statusDonutData}
              height={280}
              ariaLabel="Complaint status distribution donut chart"
              layout={{
                margin: { t: 10, r: 10, b: 36, l: 10 },
                legend: { orientation: 'h', y: -0.08 },
              }}
            />
          )}
        </section>
      </div>

      {/* Category & Severity */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-base font-semibold text-navy-900">Category Distribution</h2>
          <p className="mb-3 text-xs text-slate-500">
            Counts and share across all 7 civic issue categories.
          </p>
          {loading ? (
            <LoadingSkeleton rows={4} />
          ) : categoryBarData.length === 0 ? (
            <div className="flex h-64 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50 text-sm text-slate-500">
              No categorized complaints available.
            </div>
          ) : (
            <LazyPlotlyChart
              data={categoryBarData}
              height={280}
              ariaLabel="Complaints by category bar chart"
              layout={{
                yaxis: { rangemode: 'tozero', dtick: 1, gridcolor: '#f1f5f9' },
                margin: { t: 16, r: 16, b: 70, l: 42 },
              }}
            />
          )}
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-base font-semibold text-navy-900">Severity Distribution</h2>
          <p className="mb-3 text-xs text-slate-500">
            Reported/verified complaint severity (excludes AI-predicted severity).
          </p>
          {loading ? (
            <LoadingSkeleton rows={4} />
          ) : severityBarData.length === 0 ? (
            <div className="flex h-64 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50 text-sm text-slate-500">
              No severity records available.
            </div>
          ) : (
            <LazyPlotlyChart
              data={severityBarData}
              height={280}
              ariaLabel="Complaints by severity bar chart"
              layout={{
                yaxis: { rangemode: 'tozero', dtick: 1, gridcolor: '#f1f5f9' },
              }}
            />
          )}
        </section>
      </div>

      {/* Category x Severity Heatmap */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-base font-semibold text-navy-900">Category × Severity Heatmap</h2>
        <p className="mb-3 text-xs text-slate-500">
          Highlights which issue categories carry the highest concentration of urgent severities.
        </p>
        {loading ? (
          <LoadingSkeleton rows={4} />
        ) : heatmapData.length === 0 ? (
          <div className="flex h-56 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50 text-sm text-slate-500">
            Heatmap requires at least one complaint in scope.
          </div>
        ) : (
          <LazyPlotlyChart
            data={heatmapData}
            height={300}
            ariaLabel="Category versus severity heatmap"
            layout={{ margin: { t: 16, r: 24, b: 44, l: 145 } }}
          />
        )}
      </section>

      {/* PostGIS Geographic Analytics & Hotspots */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold text-navy-900">
              <MapPin className="h-4 w-4 text-civic-700" />
              PostGIS Geographic Analytics & Hotspots
            </h2>
            <p className="text-xs text-slate-500">
              {mapMode === 'hotspots'
                ? `DBSCAN clusters (eps: ${hotspots?.eps_meters ?? 500}m, min points: ${hotspots?.min_points ?? 2}) — ${hotspots?.total_hotspots ?? 0} hotspots detected.`
                : `ST_SnapToGrid density cells (0.01°) — ${geo?.total_cells ?? 0} cells aggregated server-side.`}
            </p>
          </div>
          <div className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1 text-xs font-medium">
            <button
              type="button"
              onClick={() => setMapMode('density')}
              className={`rounded-lg px-3 py-1.5 transition ${
                mapMode === 'density'
                  ? 'bg-navy-900 text-white shadow-sm'
                  : 'text-slate-600 hover:text-navy-900'
              }`}
            >
              Density Grid
            </button>
            <button
              type="button"
              onClick={() => setMapMode('hotspots')}
              className={`rounded-lg px-3 py-1.5 transition ${
                mapMode === 'hotspots'
                  ? 'bg-navy-900 text-white shadow-sm'
                  : 'text-slate-600 hover:text-navy-900'
              }`}
            >
              DBSCAN Hotspots
            </button>
          </div>
        </div>
        {loading ? (
          <LoadingSkeleton rows={5} />
        ) : (
          <LazyAnalyticsHotspotMap
            items={mapItems}
            mode={mapMode}
            heightClass="h-96"
            emptyMessage={
              mapMode === 'hotspots'
                ? 'No spatial hotspot clusters detected (requires at least 2 nearby complaints within 500m).'
                : 'No geolocated complaints match your current scope and filters.'
            }
          />
        )}
      </section>

      {/* Department Performance */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-3">
          <h2 className="text-base font-semibold text-navy-900">Department Performance</h2>
          <p className="text-xs text-slate-500">
            {departments?.overdue_note ??
              'Overdue counts are unavailable because no SLA deadline field exists.'}
          </p>
        </div>
        {loading ? (
          <LoadingSkeleton rows={4} />
        ) : !departments || departments.departments.length === 0 ? (
          <p className="text-sm text-slate-500">No departments found in your authorized scope.</p>
        ) : (
          <div className="space-y-6">
            <LazyPlotlyChart
              data={departmentChartData}
              height={Math.max(220, departments.departments.length * 44)}
              ariaLabel="Department assigned versus resolved complaints horizontal bar chart"
              layout={{
                barmode: 'group',
                legend: { orientation: 'h', y: 1.15 },
                margin: { t: 24, r: 16, b: 36, l: 170 },
                xaxis: { rangemode: 'tozero', dtick: 1, gridcolor: '#f1f5f9' },
              }}
            />
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                <thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Department</th>
                    <th className="px-3 py-2">Authority</th>
                    <th className="px-3 py-2 text-right">Assigned</th>
                    <th className="px-3 py-2 text-right">Pending</th>
                    <th className="px-3 py-2 text-right">Resolved</th>
                    <th className="px-3 py-2 text-right">Res. Rate</th>
                    <th className="px-3 py-2 text-right">Avg Time</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {departments.departments.map((d) => (
                    <tr key={d.department_id}>
                      <td className="px-3 py-2 font-medium text-navy-900">{d.department_name}</td>
                      <td className="px-3 py-2 text-slate-600">{d.authority_name}</td>
                      <td className="px-3 py-2 text-right">{d.assigned_complaints}</td>
                      <td className="px-3 py-2 text-right">{d.pending_complaints}</td>
                      <td className="px-3 py-2 text-right">{d.resolved_complaints}</td>
                      <td className="px-3 py-2 text-right font-semibold text-emerald-700">
                        {d.resolution_rate}%
                      </td>
                      <td className="px-3 py-2 text-right">
                        {formatHours(d.avg_resolution_time_hours)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>

      {/* Authority Comparison (Higher-level admins only) */}
      {departments && departments.authority_comparison.length > 0 && (
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="mb-3 text-base font-semibold text-navy-900">Authority Comparison</h2>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-3 py-2">Authority</th>
                  <th className="px-3 py-2">Type</th>
                  <th className="px-3 py-2 text-right">Total</th>
                  <th className="px-3 py-2 text-right">Pending</th>
                  <th className="px-3 py-2 text-right">Resolved</th>
                  <th className="px-3 py-2 text-right">Res. Rate</th>
                  <th className="px-3 py-2 text-right">Avg Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {departments.authority_comparison.map((a) => (
                  <tr key={a.authority_id}>
                    <td className="px-3 py-2 font-medium text-navy-900">{a.authority_name}</td>
                    <td className="px-3 py-2 text-slate-600">
                      {a.authority_type.replace(/_/g, ' ')}
                    </td>
                    <td className="px-3 py-2 text-right">{a.total_complaints}</td>
                    <td className="px-3 py-2 text-right">{a.pending_complaints}</td>
                    <td className="px-3 py-2 text-right">{a.resolved_complaints}</td>
                    <td className="px-3 py-2 text-right font-semibold text-emerald-700">
                      {a.resolution_rate}%
                    </td>
                    <td className="px-3 py-2 text-right">
                      {formatHours(a.avg_resolution_time_hours)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Recent Assignments */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between pb-4">
          <h2 className="text-base font-semibold text-navy-900">Recent Assignments</h2>
          <Link
            to="/government/complaints"
            className="inline-flex items-center gap-1 text-xs font-semibold text-civic-700 hover:underline"
          >
            View queue
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
        {loading ? (
          <LoadingSkeleton rows={4} />
        ) : recent.length === 0 ? (
          <EmptyState
            icon={<Inbox className="h-6 w-6" />}
            title="No assigned complaints"
            description="Complaints routed to your verified authority or department will appear here."
          />
        ) : (
          <div className="divide-y divide-slate-100">
            {recent.map((issue) => (
              <Link
                key={issue.id}
                to={`/government/complaints/${issue.id}`}
                className="flex flex-wrap items-center justify-between gap-3 py-3.5 transition hover:bg-slate-50/70"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-navy-900">{issue.title}</p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {issue.category_name || '—'} ·{' '}
                    {issue.assigned_department?.name ||
                      issue.assigned_authority?.name ||
                      'Unassigned'}{' '}
                    · {formatDate(issue.created_at)}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <AssignmentBadge status={issue.assignment_status} />
                  <StatusBadge status={issue.status} />
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
