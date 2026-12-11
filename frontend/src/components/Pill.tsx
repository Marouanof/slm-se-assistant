import { severityClasses } from "../lib/format";

export function Pill({ label, tone }: { label: string; tone?: string }) {
  const classes = tone ? severityClasses(tone) : "text-slate-600 border-slate-200 bg-slate-100 dark:text-slate-300 dark:border-slate-800 dark:bg-slate-800";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-[0.08em] ${classes}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current opacity-80" />
      {label}
    </span>
  );
}
