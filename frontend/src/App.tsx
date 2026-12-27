import { useEffect } from "react";
import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import { Shell } from "./components/Shell";
import { ShellSkeleton } from "./components/Skeleton";
import { useMe } from "./api/queries";
import { clearSession, getToken, getUser, setSession, useToken } from "./lib/auth";
import Dashboard from "./screens/Dashboard";
import CodeAnalysis from "./screens/CodeAnalysis";
import Agents from "./screens/Agents";
import Tests from "./screens/Tests";
import Benchmark from "./screens/Benchmark";
import DevOps from "./screens/DevOps";
import Security from "./screens/Security";
import Login from "./screens/Login";
import Settings from "./screens/Settings";
import Monitoring from "./screens/Monitoring";

/** Guards the app shell: no token -> /login; a token the API rejects -> cleared + /login. */
function RequireAuth() {
  const token = useToken();
  const me = useMe(!!token);

  useEffect(() => {
    if (token && me.data) {
      const stored = getToken();
      if (stored === token && JSON.stringify(getUser()) !== JSON.stringify(me.data)) {
        setSession(token, me.data);
      }
    }
  }, [token, me.data]);

  useEffect(() => {
    if (token && me.isError) clearSession();
  }, [token, me.isError]);

  if (!token) return <Navigate to="/login" replace />;
  // Session still validating: show the shell skeleton instead of flashing
  // authenticated content that an invalid token would immediately revoke.
  if (me.isPending && !me.data) return <ShellSkeleton />;
  return <Outlet />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth />}>
        <Route element={<Shell />}>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/code" element={<CodeAnalysis />} />
          <Route path="/agents" element={<Agents />} />
          <Route path="/tests" element={<Tests />} />
          <Route path="/benchmark" element={<Benchmark />} />
          <Route path="/monitoring" element={<Monitoring />} />
          <Route path="/devops" element={<DevOps />} />
          <Route path="/security" element={<Security />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Route>
      </Route>
    </Routes>
  );
}
