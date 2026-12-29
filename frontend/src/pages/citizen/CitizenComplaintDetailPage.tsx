import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Building2, Calendar, Clock, MapPin } from 'lucide-react';

import { resolveMediaUrl } from '@/api/client';
import { issuesApi } from '@/api/services';
import {
  AssignmentBadge,
  LoadingSkeleton,
  SeverityBadge,
  StatusBadge,
} from '@/components/common/UI';
import { SafeImage } from '@/components/common/SafeImage';
import { LazyIssuesMapViewer } from '@/components/map/LazyMaps';
import { AIPredictionCard } from '@/components/ml/AIPredictionCard';
import type { CivicIssue } from '@/types/api';
import { formatDateTime, shortId, STATUS_LABELS } from '@/utils/formatters';

export function CitizenComplaintDetailPage({
  backPath = '/citizen/complaints',
  backLabel = 'Back to My Complaints',
}: {
  backPath?: string;
  backLabel?: string;
} = {}) {
  const { issueId } = useParams<{ issueId: string }>();
  const [issue, setIssue] = useState<CivicIssue | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!issueId) return;
    setLoading(true);
    setError(null);
    void issuesApi
      .getById(issueId)
      .then(setIssue)
      .catch((err) => setError(err instanceof Error ? err.message : 'Unable to load complaint.'))
      .finally(() => setLoading(false));
  }, [issueId]);

  if (loading) return <LoadingSkeleton rows={5} />;

  if (error || !issue) {
    return (
      <div className="space-y-4">
        <Link
          to={backPath}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-brand-700 hover:underline"
        >
          <ArrowLeft className="h-4 w-4" />
          {backLabel}
        </Link>
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-5 py-4 text-sm text-rose-800">
          {error || 'Complaint not found.'}
        </div>
      </div>
    );
  }

  const imageUrl = resolveMediaUrl(issue.image_url);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link
            to={backPath}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-navy-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            {backLabel}
          </Link>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-navy-900">{issue.title}</h1>
          <p className="mt-1 font-mono text-xs text-slate-500">Reference #{shortId(issue.id)}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <SeverityBadge severity={issue.severity} />
          <StatusBadge status={issue.status} />
          <AssignmentBadge status={issue.assignment_status} />
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="text-sm font-semibold tracking-wider text-slate-500 uppercase">
              Description
            </h2>
            <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-700">
              {issue.description}
            </p>
            <div className="mt-4 flex flex-wrap gap-4 border-t border-slate-100 pt-4 text-xs text-slate-500">
              <span className="inline-flex items-center gap-1.5">
                <Calendar className="h-3.5 w-3.5" />
                Submitted: {formatDateTime(issue.created_at)}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Clock className="h-3.5 w-3.5" />
                Updated: {formatDateTime(issue.updated_at)}
              </span>
              {issue.resolved_at && (
                <span className="inline-flex items-center gap-1.5 text-emerald-700">
                  Resolved: {formatDateTime(issue.resolved_at)}
                </span>
              )}
            </div>
          </section>

          {imageUrl && (
            <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="mb-3 text-sm font-semibold tracking-wider text-slate-500 uppercase">
                Uploaded Photo
              </h2>
              <SafeImage src={imageUrl} alt={issue.title} />
            </section>
          )}

          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="mb-3 text-sm font-semibold tracking-wider text-slate-500 uppercase">
              Reported Location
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
              Assigned Authority
            </h2>
            <div className="mt-3 space-y-3 text-sm">
              <div>
                <p className="text-xs text-slate-500">Category</p>
                <p className="font-medium text-navy-900">{issue.category_name || '—'}</p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Local Authority</p>
                <p className="font-medium text-navy-900">
                  {issue.assigned_authority?.name || 'Awaiting jurisdiction assignment'}
                </p>
                {issue.assigned_authority && (
                  <p className="text-xs text-slate-500">
                    {issue.assigned_authority.district ? `${issue.assigned_authority.district}, ` : ''}
                    {issue.assigned_authority.state}
                  </p>
                )}
              </div>
              <div>
                <p className="text-xs text-slate-500">Responsible Department</p>
                <p className="font-medium text-navy-900">
                  {issue.assigned_department?.name || 'Pending department routing'}
                </p>
              </div>
            </div>
          </section>

          <AIPredictionCard
            issueId={issue.id}
            mode="citizen"
            submittedCategory={issue.category_name}
            submittedSeverity={issue.severity}
          />

          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="text-sm font-semibold tracking-wider text-slate-500 uppercase">
              Public Status History
            </h2>
            <ol className="mt-4 space-y-4 border-l-2 border-slate-200 pl-4">
              {issue.status_history.map((entry) => (
                <li key={entry.id} className="relative">
                  <span className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full bg-civic-600 ring-4 ring-white" />
                  <p className="text-sm font-semibold text-navy-900">
                    {STATUS_LABELS[entry.new_status]}
                  </p>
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
        </div>
      </div>
    </div>
  );
}
