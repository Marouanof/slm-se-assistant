import { useEffect } from "react";
import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import { Shell } from "./components/Shell";
import { ShellSkeleton } from "./components/Skeleton";
import { Button } from "./components/Button";
import { LogoMark } from "./components/Logo";
import { useAuthStatus, useMe } from "./api/queries";
import { ApiError } from "./api/client";
import { clearSession, getToken, getUser, setSession, useToken } from "./lib/auth";
import Dashboard from "./screens/Dashboard";
import CodeAnalysis from "./screens/CodeAnalysis";
import Agents from "./screens/Agents";
import Tests from "./screens/Tests";
import Benchmark from "./screens/Benchmark";
import DevOps from "./screens/DevOps";
import Security from "./screens/Security";
import Onboarding from "./screens/Onboarding";
import Unlock from "./screens/Unlock";
import Settings from "./screens/Settings";

function StartupError({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="onboarding-canvas flex min-h-screen flex-col items-center justify-center p-6 text-center">
      <div className="onboarding-logo-glow mb-6">
        <LogoMark size={52} />
      </div>
      <h1 className="text-xl font-semibold tracking-tight text-fg">
        Couldn&apos;t reach local DevSLM backend
      </h1>
      <p className="mt-2 max-w-sm text-sm text-slate-400">
        Make sure the local API server is running, then try again.
      </p>
      <Button variant="primary" size="md" icon="refresh" className="mt-6" onClick={onRetry}>
        Retry connection
      </Button>
    </div>
  );
}

function FullScreenLoading() {
  return (
    <div className="onboarding-canvas flex min-h-screen items-center justify-center">
      <div className="onboarding-logo-glow">
        <LogoMark size={48} />
      </div>
    </div>
  );
}

/**
 * Guards the app shell:
 * 1. First launch (setupRequired) -> /onboarding
 * 2. Returning user without valid session -> /unlock
 * 3. Configured + unlocked but onboarding incomplete -> /onboarding
 * 4. Configured + unlocked + completed -> app shell
 */
function RequireAppAccess() {
  const token = useToken();
  const statusQuery = useAuthStatus();
  const status = statusQuery.data;
  const shouldVerifyToken = !!token && !!status && !status.setupRequired;
  const me = useMe(shouldVerifyToken);

  useEffect(() => {
    if (token && me.data) {
      const stored = getToken();
      if (stored === token && JSON.stringify(getUser()) !== JSON.stringify(me.data)) {
        setSession(token, me.data);
      }
    }
  }, [token, me.data]);

  useEffect(() => {
    if (shouldVerifyToken && me.isError && me.error instanceof ApiError && me.error.status === 401) {
      clearSession();
    }
  }, [shouldVerifyToken, me.isError, me.error]);

  if (statusQuery.isPending) return <FullScreenLoading />;
  if (statusQuery.isError || !status) {
    return <StartupError onRetry={() => void statusQuery.refetch()} />;
  }
  if (status.setupRequired) return <Navigate to="/onboarding" replace />;
  if (!token) return <Navigate to="/unlock" replace />;
  if (me.isPending && !me.data) return <ShellSkeleton />;
  if (!status.onboardingCompleted) return <Navigate to="/onboarding" replace />;
  return <Outlet />;
}

/** Guards /onboarding: only accessible on first launch or when unlocked + restarting. */
function OnboardingRoute() {
  const token = useToken();
  const statusQuery = useAuthStatus();
  const status = statusQuery.data;

  if (statusQuery.isPending) return <FullScreenLoading />;
  if (statusQuery.isError || !status) {
    return <StartupError onRetry={() => void statusQuery.refetch()} />;
  }
  // If already configured and locked (no token), unlock first — never allow
  // bypassing local security by visiting /onboarding directly.
  if (!status.setupRequired && !token) {
    return <Navigate to="/unlock" replace />;
  }
  return <Onboarding />;
}

/** Guards /unlock: redirects to /onboarding on first launch. */
function UnlockRoute() {
  const token = useToken();
  const statusQuery = useAuthStatus();
  const status = statusQuery.data;

  if (statusQuery.isPending) return <FullScreenLoading />;
  if (statusQuery.isError || !status) {
    return <StartupError onRetry={() => void statusQuery.refetch()} />;
  }
  if (status.setupRequired) return <Navigate to="/onboarding" replace />;
  if (token && status.onboardingCompleted) return <Navigate to="/dashboard" replace />;
  if (token && !status.onboardingCompleted) return <Navigate to="/onboarding" replace />;
  return <Unlock />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/onboarding" element={<OnboardingRoute />} />
      <Route path="/unlock" element={<UnlockRoute />} />
      <Route path="/login" element={<Navigate to="/" replace />} />
      <Route element={<RequireAppAccess />}>
        <Route element={<Shell />}>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/code" element={<CodeAnalysis />} />
          <Route path="/agents" element={<Agents />} />
          <Route path="/tests" element={<Tests />} />
          <Route path="/benchmark" element={<Benchmark />} />
          <Route path="/devops" element={<DevOps />} />
          <Route path="/security" element={<Security />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Route>
      </Route>
    </Routes>
  );
}
