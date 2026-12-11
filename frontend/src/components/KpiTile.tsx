import { Link } from "react-router-dom";
import type { ReactNode } from "react";
import { Icon } from "./Icon";
import type { IconName } from "./Icon";

const ACCENTS = {
  brand: "bg-brand-50 text-brand-600 dark:bg-brand-500/10 dark:text-brand-400",
  success: "bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-400",
  warn: "bg-amber-50 text-amber-600 dark:bg-amber-500/10 dark:text-amber-400",
  danger: "bg-red-50 text-danger dark:bg-red-500/10",
  slate: "bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400",
} as const;

export function KpiTile({
  label,
  value,
  hint,
  to,
  icon,
  accent = "brand",
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  to?: string;
  icon?: IconName;
  accent?: keyof typeof ACCENTS;
}) {
  const inner = (
    <div className="flex h-full flex-col rounded-2xl border border-slate-200 bg-white p-4 shadow-card transition-shadow hover:border-slate-300 hover:shadow-card-hover dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700">
      <div className="flex items-start justify-between gap-2">
        <span className="text-[11px] font-medium uppercase tracking-[0.12em] text-slate-500 dark:text-slate-400">{label}</span>
        {icon && (
          <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${ACCENTS[accent]}`}>
            <Icon name={icon} size={15} />
          </span>
        )}
      </div>
      <span className="mt-3 text-2xl font-semibold tabular-nums tracking-tight text-slate-900 dark:text-slate-100">{value}</span>
      {hint && <span className="mt-1 text-xs text-slate-500 dark:text-slate-400">{hint}</span>}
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
