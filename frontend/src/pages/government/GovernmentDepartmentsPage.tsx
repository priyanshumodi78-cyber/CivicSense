import { useEffect, useState } from 'react';
import { Building2, Layers } from 'lucide-react';

import { governmentApi } from '@/api/services';
import { EmptyState, LoadingSkeleton } from '@/components/common/UI';
import type { GovernmentAuthority, GovernmentDepartment } from '@/types/api';

export function GovernmentDepartmentsPage() {
  const [authorities, setAuthorities] = useState<GovernmentAuthority[]>([]);
  const [departments, setDepartments] = useState<GovernmentDepartment[]>([]);
  const [selectedAuthorityId, setSelectedAuthorityId] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      setLoading(true);
      setError(null);
      try {
        const [auths, depts] = await Promise.all([
          governmentApi.listAuthorities(),
          governmentApi.listDepartments(),
        ]);
        setAuthorities(auths);
        setDepartments(depts);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unable to load departments.');
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const authMap = new Map(authorities.map((a) => [a.id, a]));
  const visibleDepts = selectedAuthorityId
    ? departments.filter((d) => d.authority_id === selectedAuthorityId)
    : departments;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-navy-900">
            Departments &amp; Authorities
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Authorities and departments visible within your verified government scope.
          </p>
        </div>

        {authorities.length > 1 && (
          <select
            value={selectedAuthorityId}
            onChange={(e) => setSelectedAuthorityId(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm outline-none focus:border-civic-600"
          >
            <option value="">All authorized authorities</option>
            {authorities.map((auth) => (
              <option key={auth.id} value={auth.id}>
                {auth.name}
              </option>
            ))}
          </select>
        )}
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {loading ? (
        <LoadingSkeleton rows={4} />
      ) : authorities.length === 0 ? (
        <EmptyState
          icon={<Building2 className="h-6 w-6" />}
          title="No authorities configured in your scope"
          description="Authorities and departments are created and assigned by authorized administrators."
        />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {authorities.map((auth) => (
              <div
                key={auth.id}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="rounded-xl bg-navy-50 p-2 text-navy-800">
                    <Building2 className="h-5 w-5" />
                  </div>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                      auth.is_active
                        ? 'bg-emerald-50 text-emerald-700'
                        : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    {auth.is_active ? 'Active' : 'Inactive'}
                  </span>
                </div>
                <h2 className="mt-3 text-base font-semibold text-navy-900">{auth.name}</h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  {auth.authority_type.replace(/_/g, ' ')} ·{' '}
                  {auth.district ? `${auth.district}, ` : ''}
                  {auth.state}
                </p>
              </div>
            ))}
          </div>

          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="mb-4 flex items-center gap-2 text-base font-semibold text-navy-900">
              <Layers className="h-4 w-4 text-civic-600" />
              Departments ({visibleDepts.length})
            </h2>
            {visibleDepts.length === 0 ? (
              <p className="text-sm text-slate-500">No departments found for this selection.</p>
            ) : (
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {visibleDepts.map((dept) => {
                  const auth = authMap.get(dept.authority_id);
                  return (
                    <div
                      key={dept.id}
                      className="rounded-xl border border-slate-200 bg-slate-50/50 p-4"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-xs font-semibold text-civic-700">
                          {dept.department_code}
                        </span>
                        <span className="text-[11px] text-slate-500">
                          {dept.is_active ? 'Active' : 'Inactive'}
                        </span>
                      </div>
                      <p className="mt-1.5 text-sm font-semibold text-navy-900">{dept.name}</p>
                      {auth && <p className="mt-0.5 text-xs text-slate-500">{auth.name}</p>}
                      {dept.description && (
                        <p className="mt-2 text-xs text-slate-600">{dept.description}</p>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
