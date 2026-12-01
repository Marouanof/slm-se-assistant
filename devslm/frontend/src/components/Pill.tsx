import { severityClasses } from "../lib/format";

export function Pill({ label, tone }: { label: string; tone?: string }) {
  const classes = tone ? severityClasses(tone) : "text-neutral-600 border-neutral-200 bg-neutral-50";
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[10px] uppercase tracking-[0.12em] ${classes}`}
    >
      {label}
    </span>
  );
}
