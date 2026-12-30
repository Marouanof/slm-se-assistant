import type { ReactNode } from "react";

type Tone = "default" | "success" | "warn" | "danger" | "accent";

const TONE: Record<Tone, string> = {
  default: "text-fg",
  success: "text-success",
  warn: "text-warn",
  danger: "text-danger",
  accent: "text-alav",
};

/**
 * Compact secondary metric (redesign). Pairs with `<KpiTile>`: one featured
 * tile carries the page's headline number, and a strip of `Stat` cells holds
 * the supporting metrics in far less space than a row of full KPI tiles.
 */
export function Stat({
  label,
  value,
  hint,
  tone = "default",
  className = "",
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: Tone;
  className?: string;
}) {
  return (
    <div data-stat="" className={`flex flex-col gap-1.5 px-4 py-3.5 ${className}`}>
      <span className="text-[11px] font-semibold uppercase tracking-[0.07em] text-slate-500">
        {label}
      </span>
      <span
        className={`text-2xl font-bold leading-none tracking-[-0.02em] tabular-nums ${TONE[tone]}`}
      >
        {value}
      </span>
      {hint && <span className="text-[11px] text-slate-400">{hint}</span>}
    </div>
  );
}
