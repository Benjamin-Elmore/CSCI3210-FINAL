import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router';
import type { Role } from '../api';
import { useAuth } from '../auth';
import Loading from './Loading';

// Routing convenience only: the API enforces every role and access rule on its own.
export default function RequireAuth({ roles, metrics, children }: { roles?: Role[]; metrics?: boolean; children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Loading />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  if (roles && !roles.includes(user.role)) {
    return (
      <section className="section section--page" aria-labelledby="denied-title">
        <h1 id="denied-title">Not available for your role</h1>
        <p className="meta">This page is for {roles.map(roleName).join(' or ')} accounts. You are signed in as {user.role_label}.</p>
      </section>
    );
  }
  if (metrics && !user.can_view_metrics) {
    return (
      <section className="section section--page" aria-labelledby="denied-title">
        <h1 id="denied-title">Not available on a shared test login</h1>
        <p className="meta">Stats and the audit log are only for the private Security Officer account.</p>
      </section>
    );
  }
  return <>{children}</>;
}

function roleName(role: Role): string {
  return { engineer: 'Engineer', lead: 'Project Lead', security_officer: 'Security Officer' }[role];
}
