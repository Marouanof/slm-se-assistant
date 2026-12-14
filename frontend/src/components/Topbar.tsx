import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useRepos } from "../api/queries";
import { apiPost } from "../api/client";
import { useAppStore } from "../store/useAppStore";
import { useActiveRepo } from "../lib/useActiveRepo";
import { useTheme } from "../lib/theme";
import { clearSession, initialsOf, useAuthUser } from "../lib/auth";
import { Icon } from "./Icon";
import { Select } from "./Select";

const TITLES: Record<string, string> = {
  "/dashboard": "Dashboard",
  "/code": "Code Analysis",
  "/agents": "AI Agents",
  "/tests": "Tests",
  "/models": "Models",
  "/evaluation": "Evaluation",
  "/devops": "DevOps",
  "/security": "Security",
  "/settings": "Settings",
};

function UserMenu() {
  const user = useAuthUser();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);

  const signOut = async () => {
    setOpen(false);
    try {
      await apiPost("/api/auth/logout", {});
    } catch {
      /* session is cleared client-side regardless */
    }
    clearSession();
    navigate("/login", { replace: true });
  };

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Account menu"
        title={user?.email ?? "Account"}
        className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-600 text-xs font-semibold text-white transition-colors hover:bg-brand-700 dark:bg-brand-500 dark:hover:bg-brand-400"
      >
        {initialsOf(user)}
      </button>
      {open && (
        <>
          <button
            type="button"
            aria-label="Close account menu"
            className="fixed inset-0 z-40 cursor-default"
            onClick={() => setOpen(false)}
          />
          <div
            role="menu"
            className="absolute right-0 z-50 mt-2 w-56 animate-fade-in rounded-xl border border-slate-200 bg-white p-1.5 shadow-pop dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="border-b border-slate-100 px-2.5 py-2 dark:border-slate-800">
              <p className="truncate text-sm font-medium text-slate-800 dark:text-slate-200">{user?.name ?? "Admin"}</p>
              <p className="truncate text-xs text-slate-500 dark:text-slate-400">{user?.email}</p>
            </div>
            <button
              type="button"
              role="menuitem"
              onClick={signOut}
              className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm text-slate-700 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-slate-100"
            >
              <Icon name="logout" size={16} className="text-slate-400 dark:text-slate-500" />
              Sign out
            </button>
          </div>
        </>
      )}
    </div>
  );
}

export function Topbar() {
  const { pathname } = useLocation();
  const { setActiveRepo } = useAppStore();
  const { data: repos } = useRepos();
  const repo = useActiveRepo();
  const { resolved, toggle } = useTheme();

  return (
    <header className="flex h-16 shrink-0 items-center justify-between gap-4 border-b border-slate-200/70 bg-white/70 px-6 backdrop-blur-md dark:border-slate-800/70 dark:bg-slate-900/70">
      <h1 className="text-base font-semibold tracking-tight text-slate-900 dark:text-slate-100">{TITLES[pathname] ?? "DevSLM"}</h1>

      <div className="flex items-center gap-2.5">
        <label className="flex items-center gap-2">
          <span className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-400 dark:text-slate-500">
            <Icon name="git-branch" size={12} />
            repo
          </span>
          <Select
            value={repo?.fullName ?? ""}
            onChange={(e) => setActiveRepo(e.target.value)}
            className="w-52"
            disabled={!repos?.length}
            title={repos?.length ? "Active repository" : "No repositories available"}
          >
            {!repos?.length && <option value="">No repositories</option>}
            {(repos ?? []).map((r) => (
              <option key={r.id} value={r.fullName}>
                {r.fullName}
                {r.private ? " · private" : ""}
              </option>
            ))}
          </Select>
        </label>

        <button
          type="button"
          onClick={toggle}
          aria-label={resolved === "dark" ? "Switch to light theme" : "Switch to dark theme"}
          title="Toggle theme"
          className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-500 hover:bg-slate-50 hover:text-slate-700 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-200"
        >
          <Icon name={resolved === "dark" ? "sun" : "moon"} size={16} />
        </button>

        <Link
          to="/settings"
          aria-label="Settings"
          title="Settings"
          className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-500 transition-colors hover:bg-slate-50 hover:text-slate-700 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-200"
        >
          <Icon name="settings" size={16} />
        </Link>

        <UserMenu />
      </div>
    </header>
  );
}
