import { Link, useLocation } from "react-router-dom";
import { useRepos } from "../api/queries";
import { useAppStore } from "../store/useAppStore";
import { useActiveRepo } from "../lib/useActiveRepo";
import { useTheme } from "../lib/theme";
import { Icon } from "./Icon";
import { Select } from "./Select";
import { Skeleton } from "./Skeleton";

const TITLES: Record<string, string> = {
  "/dashboard": "Dashboard",
  "/code": "Code Analysis",
  "/agents": "AI Agents",
  "/tests": "Tests",
  "/benchmark": "Benchmark",
  "/monitoring": "Monitoring",
  "/devops": "DevOps",
  "/security": "Security",
  "/settings": "Settings",
};

export function Topbar() {
  const { pathname } = useLocation();
  const { setActiveRepo } = useAppStore();
  const reposQuery = useRepos();
  const repos = reposQuery.data;
  const repo = useActiveRepo();
  const { resolved, toggle } = useTheme();

  return (
    <header className="flex h-[60px] shrink-0 items-center justify-between gap-4 border-b border-slate-200 bg-slate-100/80 px-7 backdrop-blur-md dark:border-slate-800 dark:bg-slate-950/80">
      <h1 className="text-base font-semibold tracking-tight text-slate-900 dark:text-slate-100">{TITLES[pathname] ?? "DevSLM"}</h1>

      <div className="flex items-center gap-2.5">
        <label className="flex items-center gap-2">
          <span className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-400 dark:text-slate-500">
            <Icon name="git-branch" size={12} />
            repo
          </span>
          {reposQuery.isPending ? (
            <Skeleton className="h-9 w-52 rounded-md" />
          ) : (
          <Select
            value={repo?.fullName ?? ""}
            onChange={(e) => setActiveRepo(e.target.value)}
            className="w-52"
            disabled={!repos?.length}
            title={repos?.length ? "Active repository" : reposQuery.isError ? "Couldn't load repositories" : "No repositories available"}
          >
            {!repos?.length && <option value="">{reposQuery.isError ? "Load failed — retry" : "No repositories"}</option>}
            {(repos ?? []).map((r) => (
              <option key={r.id} value={r.fullName}>
                {r.fullName}
                {r.private ? " · private" : ""}
              </option>
            ))}
          </Select>
          )}
        </label>

        <button
          type="button"
          onClick={toggle}
          aria-label={resolved === "dark" ? "Switch to light theme" : "Switch to dark theme"}
          title="Toggle theme"
          className="flex h-[34px] w-[34px] items-center justify-center rounded-md border border-slate-200 bg-white text-slate-500 hover:border-slate-300 hover:text-slate-900 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400 dark:hover:border-slate-700 dark:hover:text-slate-100"
        >
          <Icon name={resolved === "dark" ? "sun" : "moon"} size={16} />
        </button>

        <Link
          to="/settings"
          aria-label="Settings"
          title="Settings"
          className="flex h-[34px] w-[34px] items-center justify-center rounded-md border border-slate-200 bg-white text-slate-500 transition-colors hover:border-slate-300 hover:text-slate-900 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400 dark:hover:border-slate-700 dark:hover:text-slate-100"
        >
          <Icon name="settings" size={16} />
        </Link>
      </div>
    </header>
  );
}
