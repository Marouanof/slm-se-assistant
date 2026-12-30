import { useEffect, useState } from "react";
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

  useEffect(() => {
    const onResize = () => {
      if (window.innerWidth < 1024) setCollapsed(true);
    };
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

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
      className={`relative z-20 flex shrink-0 flex-col overflow-hidden border-r border-line bg-side transition-[width] duration-200 ease-[cubic-bezier(0.22,1,0.36,1)] ${
        collapsed ? "w-16" : "w-[232px]"
      }`}
    >
      {/* Header: LogoMark stays locked at x=17px (centered in w-16) with zero jump */}
      <div className="flex h-14 shrink-0 items-center overflow-hidden border-b border-line pl-[17px] pr-4">
        <LogoMark size={30} />
        <div
          className={`ml-2.5 min-w-0 whitespace-nowrap text-base font-bold tracking-[-0.014em] text-fg transition-[opacity,transform] duration-150 ${
            collapsed ? "pointer-events-none -translate-x-1 opacity-0" : "translate-x-0 opacity-100"
          }`}
          aria-hidden={collapsed}
        >
          Dev<span className="text-slate-500">SLM</span>
        </div>
      </div>

      {/* Nav: every group header keeps a fixed h-6 slot and every item keeps h-9 so
          nothing ever shifts vertically when minimizing or expanding. */}
      <nav
        className="flex flex-1 flex-col gap-4 overflow-y-auto overflow-x-hidden px-2.5 py-3.5"
        aria-label="Primary"
      >
        {GROUPS.map((group, gi) => (
          <div key={group.title} className="flex flex-col gap-0.5">
            <div className="relative flex h-6 shrink-0 items-center overflow-hidden px-2.5">
              <span
                className={`whitespace-nowrap text-[11px] font-semibold uppercase tracking-[0.09em] text-slate-500 transition-opacity duration-150 ${
                  collapsed ? "pointer-events-none opacity-0" : "opacity-100"
                }`}
                aria-hidden={collapsed}
              >
                {group.title}
              </span>
              {gi > 0 && (
                <span
                  aria-hidden="true"
                  className={`pointer-events-none absolute inset-x-2 top-1/2 -translate-y-1/2 border-t border-line transition-opacity duration-150 ${
                    collapsed ? "opacity-100" : "opacity-0"
                  }`}
                />
              )}
            </div>

            {group.items.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                title={collapsed ? item.label : undefined}
                aria-label={collapsed ? item.label : undefined}
                className={({ isActive }) =>
                  `group relative flex h-9 shrink-0 items-center overflow-hidden rounded-[10px] pl-[11px] text-[13px] transition-[color,background-color,border-color,box-shadow] duration-150 ${
                    collapsed ? "pr-0" : "pr-2.5"
                  } ${
                    isActive
                      ? "border border-line bg-hover font-semibold text-fg shadow-card"
                      : "border border-transparent text-slate-400 hover:bg-hover hover:text-fg"
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <Icon
                      name={item.icon}
                      size={18}
                      className={`shrink-0 ${
                        isActive
                          ? "text-alav"
                          : "text-slate-500 group-hover:text-slate-300"
                      }`}
                    />
                    <span
                      className={`min-w-0 truncate whitespace-nowrap transition-opacity duration-150 ${
                        collapsed ? "ml-0 w-0 opacity-0" : "ml-2.5 flex-1 opacity-100"
                      }`}
                    >
                      {item.label}
                    </span>
                    {isActive && !collapsed && (
                      <span
                        className="ml-2 h-1.5 w-1.5 shrink-0 rounded-full bg-alav"
                        aria-hidden="true"
                      />
                    )}
                  </>
                )}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>

      {/* Footer toggle: icon stays locked at x=23px (centered in w-16) */}
      <div className="shrink-0 border-t border-line">
        <button
          type="button"
          onClick={toggle}
          aria-expanded={!collapsed}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="flex h-12 w-full items-center overflow-hidden pl-[23px] pr-4 text-[13px] font-medium text-slate-400 transition-colors hover:bg-hover hover:text-fg"
        >
          <Icon
            name={collapsed ? "panel-left-open" : "panel-left-close"}
            size={17}
            className="shrink-0"
          />
          <span
            className={`ml-2.5 whitespace-nowrap transition-opacity duration-150 ${
              collapsed ? "pointer-events-none opacity-0" : "opacity-100"
            }`}
            aria-hidden={collapsed}
          >
            Collapse
          </span>
        </button>
      </div>
    </aside>
  );
}
