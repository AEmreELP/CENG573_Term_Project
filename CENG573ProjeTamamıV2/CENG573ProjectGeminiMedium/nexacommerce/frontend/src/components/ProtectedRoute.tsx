import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { LoadingSpinner } from './UIPrimitives';

export const ProtectedRoute: React.FC<{
  allowedRoles?: string[];
  children: React.ReactNode;
}> = ({ allowedRoles, children }) => {
  const { isAuthenticated, loading, hasRole } = useAuth();
  const location = useLocation();

  if (loading) {
    return <LoadingSpinner label="Checking session permissions..." />;
  }

  if (!isAuthenticated) {
    return <Navigate to={`/login?redirect=${encodeURIComponent(location.pathname)}`} replace />;
  }

  if (allowedRoles && allowedRoles.length > 0 && !hasRole(...allowedRoles)) {
    return (
      <div className="mx-auto max-w-xl py-20 px-4 text-center">
        <h1 className="text-2xl font-extrabold text-slate-900 mb-2">Access Restricted (403)</h1>
        <p className="text-sm text-slate-600">
          Your account does not hold the required role ({allowedRoles.join(', ')}) to view this management console.
        </p>
      </div>
    );
  }

  return <>{children}</>;
};
