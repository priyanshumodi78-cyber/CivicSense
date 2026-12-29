import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { FilePlus2, FileText, Search } from 'lucide-react';

import { categoriesApi, issuesApi } from '@/api/services';
import {
  AssignmentBadge,
  EmptyState,
  LoadingSkeleton,
  Pagination,
  SeverityBadge,
  StatusBadge,
} from '@/components/common/UI';
import type { CivicIssue, IssueCategory, IssueStatus } from '@/types/api';
import { formatDate, shortId } from '@/utils/formatters';

export function MyComplaintsPage({
  reportPath = '/citizen/report',
  detailBasePath = '/citizen/complaints',
  heading = 'My Complaints',
  subtitle = 'Track status, routing updates, and history for every issue you reported.',
}: {
  reportPath?: string;
  detailBasePath?: string;
  heading?: string;
  subtitle?: string;
} = {}) {
  const [issues, setIssues] = useState<CivicIssue[]>([]);
  const [categories, setCategories] = useState<IssueCategory[]>([]);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(0);
  const [statusFilter, setStatusFilter] = useState<IssueStatus | ''>('');
  const [categoryFilter, setCategoryFilter] = useState<number | ''>('');
  const [searchQuery, setSearchQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void categoriesApi.list().then(setCategories).catch(() => {});
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await issuesApi.listMy({
        page,
        page_size: 10,
        status: statusFilter || undefined,
        category_id: categoryFilter || undefined,
      });
      setIssues(data.items);
      setTotal(data.total);
      setTotalPages(data.total_pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load your complaints.');
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter, categoryFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  const query = searchQuery.trim().toLowerCase();
  const visibleIssues = query
    ? issues.filter(
        (item) =>
          item.title.toLowerCase().includes(query) ||
          item.id.toLowerCase().includes(query) ||
          (item.category_name || '').toLowerCase().includes(query),
      )
    : issues;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-navy-900">{heading}</h1>
          <p className="mt-1 text-sm text-slate-600">{subtitle}</p>
        </div>
        <Link
          to={reportPath}
          className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700"
        >
          <FilePlus2 className="h-4 w-4" />
          New Report
        </Link>
      </div>

      <div className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-3">
        <div className="relative">
          <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Filter current page by title or ID…"
            className="w-full rounded-xl border border-slate-300 py-2 pr-3 pl-9 text-sm outline-none focus:border-brand-500"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value as IssueStatus | '');
            setPage(1);
          }}
          className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-brand-500"
        >
          <option value="">All statuses</option>
          <option value="reported">Reported</option>
          <option value="verified">Verified</option>
          <option value="in_progress">In Progress</option>
          <option value="resolved">Resolved</option>
          <option value="rejected">Rejected</option>
        </select>
        <select
          value={categoryFilter}
          onChange={(e) => {
            setCategoryFilter(e.target.value ? Number(e.target.value) : '');
            setPage(1);
          }}
          className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-brand-500"
        >
          <option value="">All categories</option>
          {categories.map((cat) => (
            <option key={cat.id} value={cat.id}>
              {cat.name}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {loading ? (
        <LoadingSkeleton rows={4} />
      ) : visibleIssues.length === 0 ? (
        <EmptyState
          icon={<FileText className="h-6 w-6" />}
          title="No matching complaints"
          description="Try clearing filters or submit a new civic issue report."
        />
      ) : (
        <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs font-semibold tracking-wider text-slate-500 uppercase">
                  <th className="pb-3 pr-4">Complaint</th>
                  <th className="pb-3 pr-4">Category</th>
                  <th className="pb-3 pr-4">Severity</th>
                  <th className="pb-3 pr-4">Routing</th>
                  <th className="pb-3 pr-4">Status</th>
                  <th className="pb-3">Submitted</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visibleIssues.map((issue) => (
                  <tr key={issue.id} className="transition hover:bg-slate-50">
                    <td className="py-3.5 pr-4">
                      <Link
                        to={`${detailBasePath}/${issue.id}`}
                        className="font-semibold text-navy-900 hover:text-brand-700 hover:underline"
                      >
                        {issue.title}
                      </Link>
                      <p className="font-mono text-xs text-slate-400">#{shortId(issue.id)}</p>
                    </td>
                    <td className="py-3.5 pr-4 text-slate-600">{issue.category_name || '—'}</td>
                    <td className="py-3.5 pr-4">
                      <SeverityBadge severity={issue.severity} />
                    </td>
                    <td className="py-3.5 pr-4">
                      <AssignmentBadge status={issue.assignment_status} />
                      {issue.assigned_authority && (
                        <p className="mt-1 text-xs text-slate-500">
                          {issue.assigned_authority.name}
                        </p>
                      )}
                    </td>
                    <td className="py-3.5 pr-4">
                      <StatusBadge status={issue.status} />
                    </td>
                    <td className="py-3.5 text-xs text-slate-500">
                      {formatDate(issue.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <Pagination
            page={page}
            totalPages={totalPages}
            total={total}
            onPageChange={setPage}
          />
        </div>
      )}
    </div>
  );
}
