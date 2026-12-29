import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Bell,
  CheckCircle2,
  Clock,
  FilePlus2,
  FileText,
  Wrench,
  XCircle,
} from 'lucide-react';

import { analyticsApi } from '@/api/analytics';
import { issuesApi, notificationsApi } from '@/api/services';
import { LazyPlotlyChart } from '@/components/charts/LazyPlotlyChart';
import {
  AssignmentBadge,
  EmptyState,
  LoadingSkeleton,
  StatCard,
  StatusBadge,
} from '@/components/common/UI';
import { useAuth } from '@/context/AuthContext';
import type { AggregationPeriod, CitizenAnalyticsResponse } from '@/types/analytics';
import type { CivicIssue, NotificationItem } from '@/types/api';
import { formatDate, formatDateTime, STATUS_LABELS } from '@/utils/formatters';

const STATUS_COLORS: Record<string, string> = {
  reported: '#f59e0b',
  verified: '#0284c7',
  in_progress: '#2563eb',
  resolved: '#059669',
  rejected: '#e11d48',
};

export function CitizenDashboardPage() {
  const { user } = useAuth();
  const [recentIssues, setRecentIssues] = useState<CivicIssue[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [analytics, setAnalytics] = useState<CitizenAnalyticsResponse | null>(null);
  const [period, setPeriod] = useState<AggregationPeriod>('month');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void (async () => {
      setLoading(true);
      setError(null);
      try {
        const [stats, recent, notifs] = await Promise.all([
          analyticsApi.getCitizenMe({ aggregation_period: period }),
          issuesApi.listMy({ page: 1, page_size: 5 }),
          notificationsApi.list(false),
        ]);
        if (!active) return;
        setAnalytics(stats);
        setRecentIssues(recent.items);
        setNotifications(notifs.slice(0, 5));
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'Unable to load dashboard data.');
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [period]);

  const trendData = useMemo(() => {
    if (!analytics || analytics.trends.length === 0) return [];
    return [
      {
        x: analytics.trends.map((t) => t.period),
        y: analytics.trends.map((t) => t.new_complaints),
        type: 'scatter' as const,
        mode: 'lines+markers' as const,
        name: 'Submitted',
        line: { color: '#0f1d35', width: 2.5 },
        marker: { size: 6 },
      },
      {
        x: analytics.trends.map((t) => t.period),
        y: analytics.trends.map((t) => t.resolved_complaints),
        type: 'scatter' as const,
        mode: 'lines+markers' as const,
        name: 'Resolved',
        line: { color: '#0d9488', width: 2.5 },
        marker: { size: 6 },
      },
    ];
  }, [analytics]);

  const categoryData = useMemo(() => {
    if (!analytics) return [];
    const activeCats = analytics.categories.filter((c) => c.count > 0);
    if (activeCats.length === 0) return [];
    return [
      {
        x: activeCats.map((c) => c.category_name),
        y: activeCats.map((c) => c.count),
        type: 'bar' as const,
        marker: { color: '#0284c7' },
        hovertemplate: '%{x}: %{y}<extra></extra>',
      },
    ];
  }, [analytics]);

  const statusData = useMemo(() => {
    if (!analytics) return [];
    const nonZero = analytics.statuses.filter((s) => s.count > 0);
    if (nonZero.length === 0) return [];
    return [
      {
        labels: nonZero.map((s) => STATUS_LABELS[s.status as keyof typeof STATUS_LABELS] || s.status),
        values: nonZero.map((s) => s.count),
        type: 'pie' as const,
        hole: 0.56,
        marker: {
          colors: nonZero.map((s) => STATUS_COLORS[s.status] || '#64748b'),
        },
        textinfo: 'percent' as const,
        hovertemplate: '%{label}: %{value} (%{percent})<extra></extra>',
      },
    ];
  }, [analytics]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-navy-900">
            Welcome, {user?.full_name.split(' ')[0] || 'Citizen'}
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Personal overview of your submitted civic complaints and resolution history.
          </p>
        </div>
        <Link
          to="/citizen/report"
          className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700"
        >
          <FilePlus2 className="h-4 w-4" />
          Report a Civic Issue
        </Link>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <StatCard
          label="Total Submitted"
          value={analytics?.total_complaints ?? 0}
          icon={<FileText className="h-5 w-5" />}
          tone="navy"
        />
        <StatCard
          label="Pending"
          value={analytics?.pending_complaints ?? 0}
          icon={<Clock className="h-5 w-5" />}
          tone="amber"
        />
        <StatCard
          label="In Progress"
          value={analytics?.in_progress_complaints ?? 0}
          icon={<Wrench className="h-5 w-5" />}
          tone="blue"
        />
        <StatCard
          label="Resolved"
          value={analytics?.resolved_complaints ?? 0}
          icon={<CheckCircle2 className="h-5 w-5" />}
          tone="emerald"
        />
        <StatCard
          label="Rejected"
          value={analytics?.rejected_complaints ?? 0}
          icon={<XCircle className="h-5 w-5" />}
          tone="rose"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm lg:col-span-2">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-navy-900">Your Complaint Trends</h2>
              <p className="text-xs text-slate-500">
                Submitted vs resolved complaints over time (your account only).
              </p>
            </div>
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value as AggregationPeriod)}
              aria-label="Trend aggregation period"
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="day">Daily</option>
              <option value="week">Weekly</option>
              <option value="month">Monthly</option>
            </select>
          </div>
          {loading ? (
            <LoadingSkeleton rows={4} />
          ) : trendData.length === 0 ? (
            <div className="flex h-60 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50 text-sm text-slate-500">
              No trend history yet — submit a complaint to see progress over time.
            </div>
          ) : (
            <LazyPlotlyChart
              data={trendData}
              height={260}
              ariaLabel="Citizen complaint submission and resolution trend chart"
              layout={{
                legend: { orientation: 'h', y: 1.15 },
                yaxis: { rangemode: 'tozero', dtick: 1, gridcolor: '#f1f5f9' },
                xaxis: { gridcolor: '#f8fafc' },
              }}
            />
          )}
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="mb-1 text-base font-semibold text-navy-900">Status Distribution</h2>
          <p className="mb-3 text-xs text-slate-500">
            Resolution rate: {analytics?.resolution_rate ?? 0}%
          </p>
          {loading ? (
            <LoadingSkeleton rows={4} />
          ) : statusData.length === 0 ? (
            <div className="flex h-60 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50 text-sm text-slate-500">
              No status data yet.
            </div>
          ) : (
            <LazyPlotlyChart
              data={statusData}
              height={260}
              ariaLabel="Citizen complaint status distribution donut chart"
              layout={{
                margin: { t: 10, r: 10, b: 36, l: 10 },
                legend: { orientation: 'h', y: -0.05 },
              }}
            />
          )}
        </section>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="mb-1 text-base font-semibold text-navy-900">Your Complaints by Category</h2>
        <p className="mb-3 text-xs text-slate-500">
          Category breakdown across your personal submissions.
        </p>
        {loading ? (
          <LoadingSkeleton rows={3} />
        ) : categoryData.length === 0 ? (
          <div className="flex h-48 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50 text-sm text-slate-500">
            No category records yet.
          </div>
        ) : (
          <LazyPlotlyChart
            data={categoryData}
            height={240}
            ariaLabel="Citizen complaint category distribution bar chart"
            layout={{
              yaxis: { rangemode: 'tozero', dtick: 1, gridcolor: '#f1f5f9' },
              margin: { t: 16, r: 16, b: 60, l: 42 },
            }}
          />
        )}
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm lg:col-span-2">
          <div className="flex items-center justify-between gap-2 pb-4">
            <h2 className="text-base font-semibold text-navy-900">Recent Complaints</h2>
            <Link
              to="/citizen/complaints"
              className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700 hover:underline"
            >
              View all
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          {loading ? (
            <LoadingSkeleton rows={3} />
          ) : recentIssues.length === 0 ? (
            <EmptyState
              icon={<FileText className="h-6 w-6" />}
              title="No complaints submitted yet"
              description="Report your first civic issue with a map location and optional photo."
              action={
                <Link
                  to="/citizen/report"
                  className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700"
                >
                  <FilePlus2 className="h-4 w-4" />
                  Report Issue
                </Link>
              }
            />
          ) : (
            <div className="divide-y divide-slate-100">
              {recentIssues.map((issue) => (
                <Link
                  key={issue.id}
                  to={`/citizen/complaints/${issue.id}`}
                  className="flex flex-wrap items-center justify-between gap-3 py-3.5 transition hover:bg-slate-50/70"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-navy-900">{issue.title}</p>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {issue.category_name || 'Category'} · {formatDate(issue.created_at)}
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

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between gap-2 pb-4">
            <h2 className="text-base font-semibold text-navy-900">Recent Notifications</h2>
            <Link
              to="/citizen/notifications"
              className="text-xs font-semibold text-brand-700 hover:underline"
            >
              See all
            </Link>
          </div>

          {loading ? (
            <LoadingSkeleton rows={3} />
          ) : notifications.length === 0 ? (
            <div className="flex flex-col items-center py-8 text-center text-sm text-slate-500">
              <Bell className="mb-2 h-6 w-6 text-slate-400" />
              No notifications yet.
            </div>
          ) : (
            <div className="space-y-3">
              {notifications.map((n) => (
                <div
                  key={n.id}
                  className={`rounded-xl border p-3 text-sm ${
                    n.is_read
                      ? 'border-slate-100 bg-white'
                      : 'border-brand-100 bg-brand-50/50'
                  }`}
                >
                  <p className="font-medium text-navy-900">{n.title}</p>
                  <p className="mt-0.5 text-xs text-slate-600">{n.message}</p>
                  <p className="mt-1 text-[11px] text-slate-400">{formatDateTime(n.created_at)}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
