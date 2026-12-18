import { severityClasses } from "../lib/format";

export function Pill({ label, tone }: { label: string; tone?: string }) {
  const classes = tone ? severityClasses(tone) : "text-slate-500 bg-slate-100 dark:text-slate-400 dark:bg-slate-800";
  return (
    <span
      className={`inline-flex h-[22px] items-center gap-1.5 rounded-full px-2.5 text-xs font-medium whitespace-nowrap ${classes}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current opacity-80" />
      {label}
    </span>
  );
}
