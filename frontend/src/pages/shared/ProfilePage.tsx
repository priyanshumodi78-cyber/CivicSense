import { ShieldCheck, UserCircle2, Mail, Phone, Calendar } from 'lucide-react';

import { useAuth } from '@/context/AuthContext';
import { formatDateTime, ROLE_LABELS } from '@/utils/formatters';

export function ProfilePage({ portal }: { portal: 'citizen' | 'government' }) {
  const { user } = useAuth();
  if (!user) return null;

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-navy-900">
          {portal === 'government' ? 'Official Profile' : 'Citizen Profile'}
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Account details retrieved from the authenticated CivicSense session.
        </p>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center gap-4 border-b border-slate-200 pb-6">
          <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-navy-900 text-2xl font-bold text-white">
            {user.full_name.slice(0, 1).toUpperCase()}
          </div>
          <div>
            <h2 className="text-xl font-semibold text-navy-900">{user.full_name}</h2>
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 rounded-full border border-brand-200 bg-brand-50 px-2.5 py-0.5 text-xs font-medium text-brand-700">
                <UserCircle2 className="h-3.5 w-3.5" />
                {ROLE_LABELS[user.role]}
              </span>
              {portal === 'government' && user.official_verified && (
                <span className="inline-flex items-center gap-1 rounded-full border border-civic-100 bg-civic-50 px-2.5 py-0.5 text-xs font-medium text-civic-700">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Verified Official
                </span>
              )}
            </div>
          </div>
        </div>

        <dl className="mt-6 grid gap-5 sm:grid-cols-2">
          <div className="flex items-start gap-3">
            <Mail className="mt-0.5 h-4 w-4 text-slate-400" />
            <div>
              <dt className="text-xs font-medium text-slate-500 uppercase">Email</dt>
              <dd className="mt-0.5 text-sm font-medium text-navy-900">{user.email}</dd>
            </div>
          </div>

          <div className="flex items-start gap-3">
            <Phone className="mt-0.5 h-4 w-4 text-slate-400" />
            <div>
              <dt className="text-xs font-medium text-slate-500 uppercase">Phone</dt>
              <dd className="mt-0.5 text-sm font-medium text-navy-900">
                {user.phone_number || 'Not provided'}
              </dd>
            </div>
          </div>

          <div className="flex items-start gap-3">
            <Calendar className="mt-0.5 h-4 w-4 text-slate-400" />
            <div>
              <dt className="text-xs font-medium text-slate-500 uppercase">Member Since</dt>
              <dd className="mt-0.5 text-sm font-medium text-navy-900">
                {formatDateTime(user.created_at)}
              </dd>
            </div>
          </div>

          <div className="flex items-start gap-3">
            <ShieldCheck className="mt-0.5 h-4 w-4 text-slate-400" />
            <div>
              <dt className="text-xs font-medium text-slate-500 uppercase">Account Status</dt>
              <dd className="mt-0.5 text-sm font-medium text-navy-900">
                {user.is_active ? 'Active' : 'Inactive'}
              </dd>
            </div>
          </div>
        </dl>

        <p className="mt-6 rounded-xl bg-slate-50 px-4 py-3 text-xs text-slate-500">
          Sensitive internal fields (such as password hashes and government employee IDs) are never
          exposed by the API.
        </p>
      </div>
    </div>
  );
}
