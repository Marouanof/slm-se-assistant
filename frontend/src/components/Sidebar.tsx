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
      { to: "/benchmark", label: "Benchmark", icon: "chart" },
      { to: "/monitoring", label: "Monitoring", icon: "monitor" },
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
        collapsed ? "w-16" : "w-[244px]"
      }`}
    >
      <div
        className={`flex h-[60px] items-center border-b border-slate-200 dark:border-slate-800 ${
          collapsed ? "justify-center px-0" : "gap-2.5 px-4"
        }`}
      >
        <LogoMark size={30} />
        {!collapsed && (
          <div className="min-w-0 text-[15px] font-semibold tracking-tight text-slate-900 dark:text-slate-100">
            Dev<span className="text-slate-400 dark:text-slate-500">SLM</span>
          </div>
        )}
      </div>

      <nav
        className={`flex flex-1 flex-col gap-5 overflow-y-auto overflow-x-hidden px-2.5 py-3.5`}
        aria-label="Primary"
      >
        {GROUPS.map((group, gi) => (
          <div key={group.title} className="flex flex-col gap-0.5">
            {collapsed ? (
              gi > 0 && <div className="mx-1.5 mb-2 border-t border-slate-200 dark:border-slate-800" aria-hidden="true" />
            ) : (
              <div className="px-2.5 pb-1.5 text-xs font-medium text-slate-400 dark:text-slate-500">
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
                  `group relative flex items-center rounded-lg text-[13.5px] ${
                    collapsed ? "h-10 justify-center px-0" : "h-[34px] gap-3 px-2.5"
                  } ${
                    isActive
                      ? "bg-slate-100 font-medium text-slate-900 dark:bg-slate-800 dark:text-slate-100"
                      : "text-slate-500 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    {isActive && (
                      <span
                        className="absolute -left-2.5 top-2 bottom-2 w-[3px] rounded-r-[3px] bg-brand-600 dark:bg-brand-400"
                        aria-hidden="true"
                      />
                    )}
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

      <div className="border-t border-slate-200 p-2.5 dark:border-slate-800">
        <button
          type="button"
          onClick={toggle}
          aria-expanded={!collapsed}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className={`flex h-[34px] items-center rounded-lg text-[13px] font-medium text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:text-slate-500 dark:hover:bg-slate-800 dark:hover:text-slate-100 ${
            collapsed ? "w-full justify-center px-0" : "w-full gap-2.5 px-2.5"
          }`}
        >
          <Icon name={collapsed ? "panel-left-open" : "panel-left-close"} size={17} />
          {!collapsed && <span>Collapse</span>}
        </button>
      </div>
    </aside>
  );
}
