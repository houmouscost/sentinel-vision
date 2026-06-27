import { type ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';

import { useAuthStore } from '@/store/authStore';
import type { Role } from '@/types';

interface ProtectedRouteProps {
  children: ReactNode;
  /** Restrict access to specific roles. */
  requireRole?: Role[];
  /** Where to redirect unauthenticated users. */
  redirectTo?: string;
}

/**
 * Authentication + authorization guard. Wraps protected route elements.
 * Redirects to /login if no token, or to /dashboard if the role is
 * insufficient.
 */
export default function ProtectedRoute({
  children,
  requireRole,
  redirectTo = '/login',
}: ProtectedRouteProps) {
  const location = useLocation();
  const token = useAuthStore((s) => s.token);
  const user = useAuthStore((s) => s.user);
  const hasRole = useAuthStore((s) => s.hasRole);

  if (!token) {
    return (
      <Navigate to={redirectTo} replace state={{ from: location.pathname }} />
    );
  }

  if (requireRole && (!user || !hasRole(requireRole))) {
    return <Navigate to="/dashboard" replace />;
  }

  return <>{children}</>;
}
