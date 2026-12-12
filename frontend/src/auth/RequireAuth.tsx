import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { DATA_MODE } from "../services/api/client";
import { useAuth } from "./useAuth";

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading, authError } = useAuth();
  const location = useLocation();

  if (DATA_MODE !== "api") return children;

  if (loading) {
    return <div className="rt-auth-loading" role="status">Checking your session...</div>;
  }

  if (authError && !user) {
    return (
      <div className="rt-auth-loading" role="alert">
        <strong>Authentication unavailable</strong>
        <p>{authError}</p>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  return children;
}
