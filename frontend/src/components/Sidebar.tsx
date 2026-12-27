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
      className={`flex shrink-0 flex-col border-r border-line bg-side transition-[width] duration-200 ease-out ${
        collapsed ? "w-16" : "w-[232px]"
      }`}
    >
      <div
        className={`flex h-14 items-center border-b border-line ${
          collapsed ? "justify-center px-0" : "gap-2.5 px-4"
        }`}
      >
        <LogoMark size={30} />
        {!collapsed && (
          <div className="min-w-0 text-base font-bold tracking-[-0.014em] text-fg">
            Dev<span className="text-slate-500">SLM</span>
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
              gi > 0 && <div className="mx-1.5 mb-2 border-t border-line" aria-hidden="true" />
            ) : (
              <div className="px-2.5 pb-1.5 text-[11px] font-semibold uppercase tracking-[0.09em] text-slate-500">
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
                  `group relative flex items-center rounded-[10px] text-[13px] ${
                    collapsed ? "h-10 justify-center px-0" : "h-9 gap-2.5 px-2.5"
                  } ${
                    isActive
                      ? "border border-line bg-hover font-semibold text-fg shadow-card"
                      : "border border-transparent text-slate-400 hover:bg-hover hover:text-fg"
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    {isActive && (
                      <span
                        className="absolute right-2.5 h-1.5 w-1.5 rounded-full bg-alav"
                        aria-hidden="true"
                      />
                    )}
                    <Icon
                      name={item.icon}
                      size={18}
                      className={
                        isActive
                          ? "text-alav"
                          : "text-slate-500 group-hover:text-slate-300"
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

      <div className="border-t border-line">
        <button
          type="button"
          onClick={toggle}
          aria-expanded={!collapsed}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className={`flex h-12 w-full items-center text-[13px] font-medium text-slate-400 transition-colors hover:bg-hover hover:text-fg ${
            collapsed ? "justify-center px-0" : "gap-2.5 px-[22px]"
          }`}
        >
          <Icon name={collapsed ? "panel-left-open" : "panel-left-close"} size={17} />
          {!collapsed && <span>Collapse</span>}
        </button>
      </div>
    </aside>
  );
}
