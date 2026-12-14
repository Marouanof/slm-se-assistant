import { useState } from "react";
import { NavLink } from "react-router-dom";
import { Icon } from "./Icon";
import type { IconName } from "./Icon";
import { LogoMark } from "./Logo";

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

const STORAGE_KEY = "devslm-sidebar";

function initialCollapsed(): boolean {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "collapsed") return true;
    if (saved === "expanded") return false;
  } catch {
    /* localStorage unavailable */
  }
  // Shrink by default on narrow viewports so content keeps its room.
  return typeof window !== "undefined" && window.innerWidth < 1024;
}

export function Sidebar() {
  const [collapsed, setCollapsed] = useState<boolean>(initialCollapsed);

  const toggle = () => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(STORAGE_KEY, next ? "collapsed" : "expanded");
      } catch {
        /* localStorage unavailable */
      }
      return next;
    });
  };

  return (
    <aside
      className={`flex shrink-0 flex-col border-r border-slate-200 bg-white transition-[width] duration-200 ease-out dark:border-slate-800 dark:bg-slate-900 ${
        collapsed ? "w-[76px]" : "w-64"
      }`}
    >
      <div
        className={`flex items-center py-4 ${
          collapsed ? "justify-center px-2" : "gap-2.5 px-5"
        }`}
      >
        <LogoMark size={36} />
        {!collapsed && (
          <div className="min-w-0 leading-tight">
            <div className="truncate text-sm font-semibold tracking-tight text-slate-900 dark:text-slate-100">
              Dev<span className="text-brand-600 dark:text-brand-400">SLM</span>
            </div>
            <div className="truncate text-[10px] font-medium uppercase tracking-[0.16em] text-slate-400 dark:text-slate-500">
              AI software eng.
            </div>
          </div>
        )}
      </div>

      <nav
        className={`flex flex-1 flex-col gap-5 overflow-y-auto overflow-x-hidden py-2 ${
          collapsed ? "px-2.5" : "px-3"
        }`}
        aria-label="Primary"
      >
        {GROUPS.map((group, gi) => (
          <div key={group.title} className="flex flex-col gap-0.5">
            {collapsed ? (
              gi > 0 && <div className="mx-2 mb-2 border-t border-slate-200 dark:border-slate-800" aria-hidden="true" />
            ) : (
              <div className="px-3 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-400 dark:text-slate-500">
                {group.title}
              </div>
            )}
            {group.items.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                title={collapsed ? item.label : undefined}
                aria-label={collapsed ? item.label : undefined}
                className={({ isActive }) =>
                  `group flex items-center rounded-lg text-sm font-medium ${
                    collapsed ? "h-10 justify-center px-0" : "gap-3 px-3 py-2"
                  } ${
                    isActive
                      ? "bg-brand-50 font-semibold text-brand-800 dark:bg-brand-500/10 dark:text-brand-300"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <Icon
                      name={item.icon}
                      size={18}
                      className={
                        isActive
                          ? "text-brand-600 dark:text-brand-400"
                          : "text-slate-400 group-hover:text-slate-600 dark:text-slate-500 dark:group-hover:text-slate-300"
                      }
                    />
                    {collapsed ? (
                      <span className="sr-only">{item.label}</span>
                    ) : (
                      <span className="truncate">{item.label}</span>
                    )}
                  </>
                )}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>

      <div className={`border-t border-slate-200 p-3 dark:border-slate-800 ${collapsed ? "px-2.5" : ""}`}>
        <button
          type="button"
          onClick={toggle}
          aria-expanded={!collapsed}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className={`flex h-9 items-center rounded-lg text-xs font-medium text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100 ${
            collapsed ? "w-full justify-center px-0" : "w-full gap-2.5 px-3"
          }`}
        >
          <Icon name={collapsed ? "panel-left-open" : "panel-left-close"} size={17} />
          {!collapsed && <span>Collapse</span>}
        </button>
      </div>
    </aside>
  );
}
