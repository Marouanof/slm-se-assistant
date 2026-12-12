import { useLocation } from "react-router-dom";
import { useRepos, useSafeguards } from "../api/queries";
import { useAppStore } from "../store/useAppStore";
import { useTheme } from "../lib/theme";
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
};

export function Topbar() {
  const { pathname } = useLocation();
  const { activeRepo, setActiveRepo, activeModel, setActiveModel } = useAppStore();
  const { data: repos } = useRepos();
  const { data: safeguards } = useSafeguards();
  const { resolved, toggle } = useTheme();

  const allOn = safeguards ? safeguards.active === safeguards.total : false;

  return (
    <header className="flex h-16 shrink-0 items-center justify-between gap-4 border-b border-slate-200 bg-white/70 px-6 backdrop-blur dark:border-slate-800 dark:bg-slate-900/70">
      <h1 className="text-base font-semibold tracking-tight text-slate-900 dark:text-slate-100">{TITLES[pathname] ?? "DevSLM"}</h1>

      <div className="flex items-center gap-2.5">
        <label className="flex items-center gap-2">
          <span className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-400 dark:text-slate-500">
            <Icon name="git-branch" size={12} />
            repo
          </span>
          <Select value={activeRepo} onChange={(e) => setActiveRepo(e.target.value)} className="w-44">
            {repos?.map((r) => (
              <option key={r.id} value={r.fullName}>
                {r.fullName}
              </option>
            ))}
            {!repos?.length && <option value={activeRepo}>{activeRepo}</option>}
          </Select>
        </label>

        <label className="flex items-center gap-2">
          <span className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-400 dark:text-slate-500">
            <Icon name="cpu" size={12} />
            model
          </span>
          <Select value={activeModel} onChange={(e) => setActiveModel(e.target.value)} className="w-36">
            <option value="qwen-7b-lora">qwen-7b-lora</option>
            <option value="phi-3.5-mini">phi-3.5-mini</option>
            <option value="qwen-1.5b">qwen-1.5b</option>
          </Select>
        </label>

        {safeguards && (
          <span
            className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold ${
              allOn
                ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-400"
                : "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-400"
            }`}
          >
            <Icon name="shield-check" size={13} />
            safeguards {safeguards.active}/{safeguards.total}
          </span>
        )}

        <button
          type="button"
          onClick={toggle}
          aria-label={resolved === "dark" ? "Switch to light theme" : "Switch to dark theme"}
          title="Toggle theme"
          className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-500 hover:bg-slate-50 hover:text-slate-700 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-200"
        >
          <Icon name={resolved === "dark" ? "sun" : "moon"} size={16} />
        </button>
      </div>
    </header>
  );
}
