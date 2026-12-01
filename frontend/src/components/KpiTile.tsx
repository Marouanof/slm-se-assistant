import { Link } from "react-router-dom";
import type { ReactNode } from "react";

export function KpiTile({
  label,
  value,
  hint,
  to,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  to?: string;
}) {
  const inner = (
    <div className="flex h-full flex-col justify-between rounded-xl border border-neutral-200 bg-white p-4 hover:border-neutral-300">
      <span className="text-[10px] uppercase tracking-[0.2em] text-neutral-500">{label}</span>
      <span className="mt-3 text-2xl font-semibold tabular-nums">{value}</span>
      {hint && <span className="mt-1 text-xs text-neutral-500">{hint}</span>}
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
