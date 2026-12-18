import { useState } from "react";
import type { FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { ApiError, apiPost, errorMessage } from "../api/client";
import type { AuthUser } from "../api/types";
import { Button } from "../components/Button";
import { LogoMark } from "../components/Logo";
import { clearSession, setSession, useToken } from "../lib/auth";

interface LoginResponse {
  token: string;
  user: AuthUser;
}

const inputCls =
  "h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-600 focus:outline-none disabled:bg-slate-100 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-brand-400";

export default function Login() {
  const navigate = useNavigate();
  const token = useToken();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (token) return <Navigate to="/dashboard" replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const res = await apiPost<LoginResponse>("/api/auth/login", { email: email.trim(), password });
      setSession(res.token, res.user);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      clearSession();
      setError(
        err instanceof ApiError && err.code === "BAD_CREDENTIALS"
          ? "Incorrect email or password."
          : errorMessage(err),
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-6 dark:bg-slate-950">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex flex-col items-center gap-3 text-center">
          <LogoMark size={48} />
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-slate-900 dark:text-slate-100">
              Dev<span className="text-slate-400 dark:text-slate-500">SLM</span>
            </h1>
            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
              Sign in with the admin account to continue.
            </p>
          </div>
        </div>

        <form
          onSubmit={submit}
          className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
        >
          {error && (
            <p className="mb-4 rounded-lg border border-danger/25 bg-danger/10 px-3 py-2 text-xs text-danger dark:text-red-400">
              {error}
            </p>
          )}
          <label className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300" htmlFor="login-email">
            Email
          </label>
          <input
            id="login-email"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="admin@devslm.local"
            className={inputCls}
            disabled={busy}
          />
          <label className="mb-1.5 mt-4 block text-xs font-medium text-slate-700 dark:text-slate-300" htmlFor="login-password">
            Password
          </label>
          <input
            id="login-password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            className={inputCls}
            disabled={busy}
          />
          <Button type="submit" variant="primary" size="md" className="mt-5 w-full" loading={busy} disabled={busy || !email || !password}>
            Sign in
          </Button>
        </form>
      </div>
    </div>
  );
}
