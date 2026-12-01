import { useLocation } from "react-router-dom";
import { useRepos, useSafeguards } from "../api/queries";
import { useAppStore } from "../store/useAppStore";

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

  return (
    <header className="flex h-14 items-center justify-between gap-4 border-b border-neutral-200 bg-white px-6">
      <h1 className="text-sm font-semibold tracking-tight">{TITLES[pathname] ?? "DevSLM"}</h1>
      <div className="flex items-center gap-3 text-xs">
        <label className="flex items-center gap-2 text-neutral-500">
          <span className="uppercase tracking-[0.16em] text-[10px]">repo</span>
          <select
            className="rounded-lg border border-neutral-200 bg-white px-2 py-1 text-xs"
            value={activeRepo}
            onChange={(e) => setActiveRepo(e.target.value)}
          >
            {repos?.map((r) => (
              <option key={r.id} value={r.fullName}>
                {r.fullName}
              </option>
            ))}
            {!repos?.length && <option value={activeRepo}>{activeRepo}</option>}
          </select>
        </label>
        <label className="flex items-center gap-2 text-neutral-500">
          <span className="uppercase tracking-[0.16em] text-[10px]">model</span>
          <select
            className="rounded-lg border border-neutral-200 bg-white px-2 py-1 text-xs"
            value={activeModel}
            onChange={(e) => setActiveModel(e.target.value)}
          >
            <option value="qwen-7b-lora">qwen-7b-lora</option>
            <option value="phi-3.5-mini">phi-3.5-mini</option>
            <option value="qwen-1.5b">qwen-1.5b</option>
          </select>
        </label>
        {safeguards && (
          <span className="rounded-lg border border-neutral-200 px-2 py-1 text-[10px] uppercase tracking-[0.12em] text-neutral-500">
            safeguards {safeguards.active}/{safeguards.total}
          </span>
        )}
      </div>
    </header>
  );
}
