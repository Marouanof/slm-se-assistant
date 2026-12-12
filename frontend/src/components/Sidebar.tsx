import { NavLink } from "react-router-dom";
import { useModels } from "../api/queries";
import { Icon } from "./Icon";
import type { IconName } from "./Icon";

interface NavItem {
  to: string;
  label: string;
  icon: IconName;
}

const GROUPS: { title: string; items: NavItem[] }[] = [
  {
    title: "Workspace",
    items: [
      { to: "/dashboard", label: "Dashboard", icon: "dashboard" },
      { to: "/code", label: "Code Analysis", icon: "code" },
      { to: "/agents", label: "AI Agents", icon: "bot" },
      { to: "/tests", label: "Tests", icon: "flask" },
    ],
  },
  {
    title: "Model ops",
    items: [
      { to: "/models", label: "Models", icon: "cpu" },
      { to: "/evaluation", label: "Evaluation", icon: "chart" },
      { to: "/devops", label: "DevOps", icon: "rocket" },
      { to: "/security", label: "Security", icon: "shield" },
    ],
  },
];

export function Sidebar() {
  const { data: models, isLoading, isError } = useModels();
  const ready = models?.models.filter((m) => m.ready).length ?? 0;
  const total = models?.models.length ?? 0;

  const tone = isError
    ? { dot: "bg-danger", text: "Inference offline" }
    : isLoading
      ? { dot: "bg-slate-400", text: "Checking inference…" }
      : { dot: "bg-emerald-500", text: `Inference live · ${ready}/${total}` };

  return (
    <aside className="flex w-64 shrink-0 flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center gap-2.5 px-5 py-4">
        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 text-white shadow-sm">
          <Icon name="sparkles" size={18} />
        </span>
        <div className="leading-tight">
          <div className="text-sm font-semibold tracking-tight text-slate-900 dark:text-slate-100">DevSLM</div>
          <div className="text-[10px] font-medium uppercase tracking-[0.16em] text-slate-400 dark:text-slate-500">AI software eng.</div>
        </div>
      </div>

      <nav className="flex flex-1 flex-col gap-5 overflow-y-auto px-3 py-2">
        {GROUPS.map((group) => (
          <div key={group.title} className="flex flex-col gap-0.5">
            <div className="px-3 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-400 dark:text-slate-500">
              {group.title}
            </div>
            {group.items.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `group flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium ${
                    isActive
                      ? "bg-brand-600 text-white shadow-sm"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <Icon
                      name={item.icon}
                      size={17}
                      className={isActive ? "text-white" : "text-slate-400 group-hover:text-slate-600 dark:text-slate-500 dark:group-hover:text-slate-300"}
                    />
                    {item.label}
                  </>
                )}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>

      <div className="border-t border-slate-100 p-3 dark:border-slate-800">
        <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 dark:border-slate-800 dark:bg-slate-950">
          <span className="flex items-center gap-2 text-[11px] font-medium text-slate-600 dark:text-slate-400" title={models?.default}>
            <span className={`relative flex h-2 w-2`}>
              {!isError && !isLoading && (
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
              )}
              <span className={`relative inline-flex h-2 w-2 rounded-full ${tone.dot}`} />
            </span>
            {tone.text}
          </span>
          <span className="text-[10px] font-medium uppercase tracking-[0.14em] text-slate-400 dark:text-slate-500">v0.1</span>
        </div>
      </div>
    </aside>
  );
}
