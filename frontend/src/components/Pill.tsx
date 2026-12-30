import { severityClasses } from "../lib/format";

export function Pill({ label, tone }: { label: string; tone?: string }) {
  const classes = tone ? severityClasses(tone) : "border border-line bg-raised text-slate-400";
  return (
    <span
      className={`inline-flex h-[22px] items-center gap-1.5 rounded-full border border-line px-2.5 py-px text-xs font-medium whitespace-nowrap ${classes}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current opacity-80" />
      {label}
    </span>
  );
}
