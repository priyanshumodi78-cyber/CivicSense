import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Building2, History, MapPin, ShieldCheck } from 'lucide-react';

import { resolveMediaUrl } from '@/api/client';
import { governmentApi, issuesApi } from '@/api/services';
import {
  AssignmentBadge,
  ConfirmDialog,
  LoadingSkeleton,
  SeverityBadge,
  StatusBadge,
} from '@/components/common/UI';
import { SafeImage } from '@/components/common/SafeImage';
import { LazyIssuesMapViewer } from '@/components/map/LazyMaps';
import { AIPredictionCard } from '@/components/ml/AIPredictionCard';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import type { CivicIssue, IssueAssignment, IssueStatus } from '@/types/api';
import {
  ALLOWED_NEXT_STATUSES,
  ASSIGNMENT_LABELS,
  formatDateTime,
  shortId,
  STATUS_LABELS,
} from '@/utils/formatters';

export function GovernmentComplaintDetailPage() {
  const { issueId } = useParams<{ issueId: string }>();
  const { showToast } = useToast();
  const { refreshUnreadCount } = useAuth();

  const [issue, setIssue] = useState<CivicIssue | null>(null);
  const [assignmentHistory, setAssignmentHistory] = useState<IssueAssignment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [pendingStatus, setPendingStatus] = useState<IssueStatus | null>(null);
  const [remarks, setRemarks] = useState('');
  const [isInternal, setIsInternal] = useState(false);
  const [updating, setUpdating] = useState(false);

  const load = useCallback(async () => {
    if (!issueId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await issuesApi.getById(issueId);
      setIssue(data);
      // Assignment history is best-effort (fails cleanly if issue is unassigned outside official scope).
      try {
        const hist = await governmentApi.getIssueAssignmentHistory(issueId);
        setAssignmentHistory(hist);
      } catch {
        setAssignmentHistory([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load complaint details.');
    } finally {
      setLoading(false);
    }
  }, [issueId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function confirmStatusChange() {
    if (!issue || !pendingStatus) return;
    setUpdating(true);
    try {
      const updated = await issuesApi.update(issue.id, {
        status: pendingStatus,
        remarks: remarks.trim() || undefined,
        is_internal: isInternal,
      });
      setIssue(updated);
      setPendingStatus(null);
      setRemarks('');
      setIsInternal(false);
      await refreshUnreadCount();
      showToast(`Status updated to ${STATUS_LABELS[pendingStatus]}.`, 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Status update failed.', 'error');
    } finally {
      setUpdating(false);
    }
  }

  if (loading) return <LoadingSkeleton rows={5} />;

  if (error || !issue) {
    return (
      <div className="space-y-4">
        <Link
          to="/government/complaints"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-civic-700 hover:underline"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Assigned Queue
        </Link>
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-5 py-4 text-sm text-rose-800">
          {error || 'Complaint not found or outside your authorized scope.'}
        </div>
      </div>
    );
  }

  const nextStatuses = ALLOWED_NEXT_STATUSES[issue.status] || [];
  const imageUrl = resolveMediaUrl(issue.image_url);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link
            to="/government/complaints"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-navy-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Assigned Queue
          </Link>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-navy-900">{issue.title}</h1>
          <p className="mt-1 font-mono text-xs text-slate-500">ID #{shortId(issue.id)}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <SeverityBadge severity={issue.severity} />
          <StatusBadge status={issue.status} />
          <AssignmentBadge status={issue.assignment_status} />
        </div>
      </div>

      {/* Permitted Workflow Actions */}
      {nextStatuses.length > 0 && (
        <section className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-civic-100 bg-civic-50/70 p-4">
          <div className="flex items-center gap-2 text-sm font-medium text-navy-900">
            <ShieldCheck className="h-5 w-5 text-civic-700" />
            <span>Authorized status actions:</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {nextStatuses.map((next) => (
              <button
                key={next}
                type="button"
                onClick={() => setPendingStatus(next)}
                className={`rounded-lg px-3.5 py-2 text-sm font-semibold text-white transition ${
                  next === 'rejected'
                    ? 'bg-rose-600 hover:bg-rose-700'
                    : next === 'resolved'
                      ? 'bg-emerald-600 hover:bg-emerald-700'
                      : 'bg-navy-900 hover:bg-navy-800'
                }`}
              >
                Mark as {STATUS_LABELS[next]}
              </button>
            ))}
          </div>
        </section>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="text-sm font-semibold tracking-wider text-slate-500 uppercase">
              Complaint Details
            </h2>
            <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-700">
              {issue.description}
            </p>
            <div className="mt-4 grid gap-3 border-t border-slate-100 pt-4 text-xs text-slate-600 sm:grid-cols-2">
              <div>
                <span className="text-slate-400">Category:</span>{' '}
                <span className="font-medium text-navy-900">{issue.category_name || '—'}</span>
              </div>
              <div>
                <span className="text-slate-400">Submitted:</span>{' '}
                {formatDateTime(issue.created_at)}
              </div>
              <div>
                <span className="text-slate-400">Updated:</span>{' '}
                {formatDateTime(issue.updated_at)}
              </div>
              <div>
                <span className="text-slate-400">Resolved:</span>{' '}
                {formatDateTime(issue.resolved_at)}
              </div>
            </div>
          </section>

          {imageUrl && (
            <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="mb-3 text-sm font-semibold tracking-wider text-slate-500 uppercase">
                Evidence Photo
              </h2>
              <SafeImage src={imageUrl} alt={issue.title} />
            </section>
          )}

          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="mb-3 text-sm font-semibold tracking-wider text-slate-500 uppercase">
              Location Map
            </h2>
            <LazyIssuesMapViewer
              points={[
                {
                  id: issue.id,
                  latitude: issue.latitude,
                  longitude: issue.longitude,
                  label: issue.title,
                  sublabel: issue.address || `${issue.latitude.toFixed(5)}, ${issue.longitude.toFixed(5)}`,
                },
              ]}
              heightClass="h-64"
            />
            <p className="mt-2.5 flex items-center gap-1.5 text-xs text-slate-500">
              <MapPin className="h-3.5 w-3.5" />
              {issue.address ? `${issue.address} · ` : ''}
              <span className="font-mono">
                {issue.latitude.toFixed(6)}, {issue.longitude.toFixed(6)}
              </span>
            </p>
          </section>
        </div>

        <div className="space-y-6">
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="flex items-center gap-2 text-sm font-semibold tracking-wider text-slate-500 uppercase">
              <Building2 className="h-4 w-4 text-civic-600" />
              Routing Scope
            </h2>
            <div className="mt-3 space-y-3 text-sm">
              <div>
                <p className="text-xs text-slate-500">Authority</p>
                <p className="font-medium text-navy-900">
                  {issue.assigned_authority?.name || 'Unassigned'}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Department</p>
                <p className="font-medium text-navy-900">
                  {issue.assigned_department?.name || 'Not assigned'}
                </p>
              </div>
            </div>
          </section>

          <AIPredictionCard
            issueId={issue.id}
            mode="government"
            submittedCategory={issue.category_name}
            submittedSeverity={issue.severity}
          />

          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="flex items-center gap-2 text-sm font-semibold tracking-wider text-slate-500 uppercase">
              <History className="h-4 w-4 text-brand-600" />
              Status History
            </h2>
            <ol className="mt-4 space-y-4 border-l-2 border-slate-200 pl-4">
              {issue.status_history.map((entry) => (
                <li key={entry.id} className="relative">
                  <span
                    className={`absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full ring-4 ring-white ${
                      entry.is_internal ? 'bg-amber-500' : 'bg-civic-600'
                    }`}
                  />
                  <div className="flex items-center gap-2">
                    <p className="text-sm font-semibold text-navy-900">
                      {STATUS_LABELS[entry.new_status]}
                    </p>
                    {entry.is_internal && (
                      <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800 uppercase">
                        Internal
                      </span>
                    )}
                  </div>
                  {entry.remarks && (
                    <p className="mt-0.5 text-xs text-slate-600">{entry.remarks}</p>
                  )}
                  <p className="mt-1 text-[11px] text-slate-400">
                    {formatDateTime(entry.created_at)}
                  </p>
                </li>
              ))}
            </ol>
          </section>

          {assignmentHistory.length > 0 && (
            <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-sm font-semibold tracking-wider text-slate-500 uppercase">
                Assignment History
              </h2>
              <ul className="mt-3 space-y-3">
                {assignmentHistory.map((item) => (
                  <li
                    key={item.id}
                    className={`rounded-xl border p-3 text-xs ${
                      item.is_current
                        ? 'border-civic-200 bg-civic-50/50'
                        : 'border-slate-100 bg-slate-50/50'
                    }`}
                  >
                    <p className="font-semibold text-navy-900">
                      {ASSIGNMENT_LABELS[item.assignment_status]}
                      {item.is_current && ' (Current)'}
                    </p>
                    {item.remarks && <p className="mt-0.5 text-slate-600">{item.remarks}</p>}
                    <p className="mt-1 text-[11px] text-slate-400">
                      {formatDateTime(item.assigned_at)}
                    </p>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </div>

      <ConfirmDialog
        open={pendingStatus !== null}
        title={pendingStatus ? `Transition to ${STATUS_LABELS[pendingStatus]}?` : ''}
        message="This updates the complaint status and appends an immutable audit record. Public updates also notify the citizen."
        confirmLabel={pendingStatus ? `Confirm ${STATUS_LABELS[pendingStatus]}` : 'Confirm'}
        destructive={pendingStatus === 'rejected'}
        isSubmitting={updating}
        onConfirm={() => void confirmStatusChange()}
        onCancel={() => {
          setPendingStatus(null);
          setRemarks('');
          setIsInternal(false);
        }}
      >
        <div className="space-y-3">
          <div>
            <label htmlFor="status-remarks" className="block text-xs font-medium text-slate-700">
              Remarks (optional)
            </label>
            <textarea
              id="status-remarks"
              rows={3}
              value={remarks}
              onChange={(e) => setRemarks(e.target.value)}
              placeholder="Document verification note, dispatch details, or reason…"
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-civic-600"
            />
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={isInternal}
              onChange={(e) => setIsInternal(e.target.checked)}
              className="rounded border-slate-300"
            />
            Mark as internal note (hidden from citizen portal)
          </label>
        </div>
      </ConfirmDialog>
    </div>
  );
}
