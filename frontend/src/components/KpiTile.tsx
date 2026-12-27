import { Link } from "react-router-dom";
import type { ReactNode } from "react";
import { Icon } from "./Icon";
import type { IconName } from "./Icon";

// Wireframe KPI accents: each tile carries one pastel identity (top-right
// radial wash + bottom hairline, via `.kpi-tile`), a tinted ring chip, a
// large tabular value and an optional hint pill.
const ACCENTS = {
  yellow: { a: "#f1f0a0", chip: "border-ayellow/25 bg-ayellow/10 text-ayellow" },
  mint: { a: "#cfddcc", chip: "border-amint/25 bg-amint/10 text-amint" },
  lav: { a: "#c9d0ec", chip: "border-alav/25 bg-alav/10 text-alav" },
  pink: { a: "#eccce1", chip: "border-apink/25 bg-apink/10 text-apink" },
  // Legacy keys map onto the nearest pastel so existing callers keep working.
  brand: { a: "#c9d0ec", chip: "border-alav/25 bg-alav/10 text-alav" },
  success: { a: "#3ddc84", chip: "border-success/25 bg-success/10 text-success" },
  warn: { a: "#ffa23a", chip: "border-warn/25 bg-warn/10 text-warn" },
  danger: { a: "#ff6b6b", chip: "border-danger/25 bg-danger/10 text-danger" },
  slate: { a: "#9d9da6", chip: "border-line bg-raised text-slate-400" },
} as const;

export function KpiTile({
  label,
  value,
  hint,
  to,
  icon,
  accent = "lav",
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  to?: string;
  icon?: IconName;
  accent?: keyof typeof ACCENTS;
}) {
  const tint = ACCENTS[accent];
  const inner = (
    <div
      className="kpi-tile relative flex h-full min-h-[140px] flex-col overflow-hidden rounded-[14px] border border-line px-5 py-5 shadow-card transition-colors hover:border-white/20"
      style={{ "--a": tint.a } as React.CSSProperties}
    >
      <div className="flex items-center gap-3">
        {icon && (
          <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-[9px] border ${tint.chip}`}>
            <Icon name={icon} size={16} />
          </span>
        )}
        <span className="truncate text-sm font-medium text-slate-400">{label}</span>
      </div>
      <div className="mt-auto flex flex-wrap items-end justify-between gap-2 pt-4">
        <span className="text-4xl font-bold leading-none tracking-[-0.03em] tabular-nums text-fg">{value}</span>
        {hint && (
          <span className="whitespace-nowrap rounded-full border border-line px-2.5 py-0.5 text-xs text-slate-400">
            {hint}
          </span>
        )}
      </div>
    </div>
  );
  return to ? (
    <Link to={to} className="block h-full">
      {inner}
    </Link>
  ) : (
    inner
  );
}
