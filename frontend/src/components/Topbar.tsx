import { Link, useLocation } from "react-router-dom";
import { useRepos } from "../api/queries";
import { useAppStore } from "../store/useAppStore";
import { useActiveRepo } from "../lib/useActiveRepo";
import { Icon } from "./Icon";
import { Select } from "./Select";
import { Skeleton } from "./Skeleton";

const TITLES: Record<string, string> = {
  "/dashboard": "Dashboard",
  "/code": "Code Analysis",
  "/agents": "AI Agents",
  "/tests": "Tests",
  "/benchmark": "Benchmark",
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

  return (
    <header className="relative z-10 flex h-14 shrink-0 items-center justify-between gap-2 border-b border-line bg-side/70 px-4 shadow-[inset_0_-1px_0_rgba(255,255,255,0.03)] backdrop-blur-xl backdrop-saturate-150 sm:gap-4 sm:px-6">
      <h1 className="min-w-0 truncate text-base font-semibold tracking-[-0.014em] text-fg">{TITLES[pathname] ?? "DevSLM"}</h1>

      <div className="flex shrink-0 items-center gap-2">
        <label className="flex items-center gap-2">
          <span className="hidden items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.06em] text-slate-400 sm:flex">
            <Icon name="git-branch" size={12} />
            repo
          </span>
          {reposQuery.isPending ? (
            <Skeleton className="h-9 w-36 rounded-[10px] sm:w-52" />
          ) : (
          <Select
            value={repo?.fullName ?? ""}
            onChange={(e) => setActiveRepo(e.target.value)}
            className="w-36 max-w-[46vw] sm:w-52"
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

        <Link
          to="/settings"
          aria-label="Settings"
          title="Settings"
          className="flex h-9 w-9 items-center justify-center rounded-[10px] border border-line bg-white/[0.035] text-slate-400 shadow-card backdrop-blur-md transition-colors hover:bg-hover hover:text-fg active:bg-press"
        >
          <Icon name="settings" size={16} />
        </Link>
      </div>
    </header>
  );
}
