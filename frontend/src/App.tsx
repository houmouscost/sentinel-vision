import { useEffect } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';

import AppLayout from '@/components/layout/AppLayout';
import ProtectedRoute from '@/components/auth/ProtectedRoute';
import { useAuthStore } from '@/store/authStore';
import { clearTokens } from '@/lib/api';
import { wsClient } from '@/lib/ws';

import Login from '@/pages/Login';
import Dashboard from '@/pages/Dashboard';
import Cameras from '@/pages/Cameras';
import LiveView from '@/pages/LiveView';
import Events from '@/pages/Events';
import Incidents from '@/pages/Incidents';
import Evidence from '@/pages/Evidence';
import Reports from '@/pages/Reports';
import Settings from '@/pages/Settings';

export default function App() {
  const token = useAuthStore((s) => s.token);
  const location = useLocation();

  // Reactively (dis)connect the realtime socket based on auth state.
  useEffect(() => {
    if (token) {
      wsClient.connect();
    } else {
      wsClient.disconnect();
    }
  }, [token]);

  // Listen for forced-logout events (e.g. refresh-token failure).
  useEffect(() => {
    const handler = () => {
      clearTokens();
      useAuthStore.getState().logout();
    };
    window.addEventListener('auth:logout', handler);
    return () => window.removeEventListener('auth:logout', handler);
  }, []);

  // Redirect to login if not authenticated and on a protected path.
  if (!token && location.pathname !== '/login') {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }
  if (token && location.pathname === '/login') {
    return <Navigate to="/dashboard" replace />;
  }

  return (
    <Routes>
      <Route path="/login" element={<Login />} />

      <Route
        element={
          <ProtectedRoute>
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/cameras" element={<Cameras />} />
        <Route path="/live" element={<LiveView />} />
        <Route path="/events" element={<Events />} />
        <Route path="/incidents" element={<Incidents />} />
        <Route path="/evidence" element={<Evidence />} />
        <Route path="/reports" element={<Reports />} />
        <Route
          path="/settings"
          element={
            <ProtectedRoute requireRole={['super_admin', 'admin']}>
              <Settings />
            </ProtectedRoute>
          }
        />
      </Route>

      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}
