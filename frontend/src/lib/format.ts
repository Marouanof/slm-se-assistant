export function formatNumber(n: number): string {
  return new Intl.NumberFormat("en-US").format(n);
}

export function formatPercent(value: number, digits = 0): string {
  return `${(value * 100).toFixed(digits)}%`;
}

export function formatMs(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)}s` : `${ms}ms`;
}

export function formatUsd(value: number): string {
  return `$${value.toFixed(2)}`;
}

export function severityClasses(severity: string): string {
  switch (severity) {
    case "critical":
    case "danger":
      return "text-danger border-danger/25 bg-danger/10 dark:text-red-400";
    case "warning":
    case "warn":
      return "text-amber-700 border-warn/30 bg-warn/10 dark:text-amber-400";
    case "success":
      return "text-emerald-700 border-success/25 bg-success/10 dark:text-emerald-400";
    default:
      return "text-slate-600 border-slate-200 bg-slate-100 dark:text-slate-300 dark:border-slate-700 dark:bg-slate-800";
  }
}

export function relativeTime(iso?: string | null): string {
  if (!iso) return "—";
  const then = new Date(iso).getTime();
  const diff = Math.max(0, Date.now() - then);
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}
