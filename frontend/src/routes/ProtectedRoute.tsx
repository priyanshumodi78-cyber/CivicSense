import { Navigate, Outlet, useLocation } from 'react-router-dom';

import { LoadingSkeleton } from '@/components/common/UI';
import { useAuth } from '@/context/AuthContext';
import { isGovernmentRole, type PortalType } from '@/types/api';

/**
 * Enforce portal separation on the client (backend authorization remains authoritative).
 */
export function ProtectedRoute({ requiredPortal }: { requiredPortal: PortalType }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="mx-auto max-w-4xl p-8">
        <LoadingSkeleton rows={4} />
      </div>
    );
  }

  if (!user) {
    const loginPath = requiredPortal === 'government' ? '/government/login' : '/citizen/login';
    return <Navigate to={loginPath} state={{ from: location.pathname }} replace />;
  }

  const userIsGov = isGovernmentRole(user.role);
  if (requiredPortal === 'government' && !userIsGov) {
    return <Navigate to="/citizen/dashboard" replace />;
  }
  if (requiredPortal === 'citizen' && userIsGov) {
    return <Navigate to="/government/dashboard" replace />;
  }

  return <Outlet />;
}
