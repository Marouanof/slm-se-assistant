import { NavLink } from "react-router-dom";

const NAV = [
  { to: "/dashboard", label: "Dashboard" },
  { to: "/code", label: "Code Analysis" },
  { to: "/agents", label: "AI Agents" },
  { to: "/tests", label: "Tests" },
  { to: "/models", label: "Models" },
  { to: "/evaluation", label: "Evaluation" },
  { to: "/devops", label: "DevOps" },
  { to: "/security", label: "Security" },
];

export function Sidebar() {
  return (
    <aside className="flex w-60 shrink-0 flex-col border-r border-neutral-200 bg-white">
      <div className="border-b border-neutral-200 px-4 py-4">
        <div className="text-sm font-semibold tracking-tight">DevSLM</div>
        <div className="mt-0.5 text-[10px] uppercase tracking-[0.2em] text-neutral-500">
          AI software eng.
        </div>
      </div>
      <nav className="flex flex-1 flex-col gap-1 p-2">
        {NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) =>
              `rounded-lg px-3 py-2 text-sm transition-colors ${
                isActive
                  ? "bg-neutral-900 text-white"
                  : "text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900"
              }`
            }
          >
            {item.label}
          </NavLink>
        ))}
      </nav>
      <div className="border-t border-neutral-200 px-4 py-3 text-[10px] uppercase tracking-[0.16em] text-neutral-400">
        mock inference · v0.1
      </div>
    </aside>
  );
}
