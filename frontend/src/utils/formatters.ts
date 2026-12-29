import type { AssignmentStatus, IssueSeverity, IssueStatus, UserRole } from '@/types/api';

export const STATUS_LABELS: Record<IssueStatus, string> = {
  reported: 'Reported',
  verified: 'Verified',
  in_progress: 'In Progress',
  resolved: 'Resolved',
  rejected: 'Rejected',
};

export const STATUS_BADGE_CLASSES: Record<IssueStatus, string> = {
  reported: 'bg-amber-50 text-amber-800 border-amber-200',
  verified: 'bg-blue-50 text-blue-800 border-blue-200',
  in_progress: 'bg-indigo-50 text-indigo-800 border-indigo-200',
  resolved: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  rejected: 'bg-rose-50 text-rose-800 border-rose-200',
};

export const SEVERITY_LABELS: Record<IssueSeverity, string> = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
  critical: 'Critical',
};

export const SEVERITY_BADGE_CLASSES: Record<IssueSeverity, string> = {
  low: 'bg-slate-100 text-slate-700 border-slate-200',
  medium: 'bg-sky-50 text-sky-800 border-sky-200',
  high: 'bg-orange-50 text-orange-800 border-orange-200',
  critical: 'bg-red-50 text-red-800 border-red-200',
};

export const ASSIGNMENT_LABELS: Record<AssignmentStatus, string> = {
  unassigned: 'Awaiting Assignment',
  needs_manual_review: 'Needs Manual Review',
  jurisdiction_identified: 'Jurisdiction Identified',
  authority_assigned: 'Authority Assigned',
  department_assigned: 'Department Assigned',
  official_assigned: 'Official Assigned',
  reassigned: 'Reassigned',
  in_progress: 'In Progress',
  resolved: 'Resolved',
  rejected: 'Rejected',
};

export const ROLE_LABELS: Record<UserRole, string> = {
  citizen: 'Citizen',
  admin: 'Administrator',
  government_official: 'Government Official',
  department_admin: 'Department Admin',
  authority_admin: 'Authority Admin',
  super_admin: 'Super Admin',
};

export const ALLOWED_NEXT_STATUSES: Record<IssueStatus, IssueStatus[]> = {
  reported: ['verified', 'rejected'],
  verified: ['in_progress', 'rejected'],
  in_progress: ['resolved', 'rejected'],
  resolved: ['in_progress'],
  rejected: [],
};

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
}

export function shortId(id: string): string {
  return id.slice(0, 8).toUpperCase();
}
