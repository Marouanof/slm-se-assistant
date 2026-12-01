import type { ReactNode } from "react";

/** Centered empty-state block used across screens. */
export function EmptyState({
  title,
  hint,
  action,
}: {
  title: string;
  hint?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-2 py-10 text-center">
      <div className="flex h-8 w-8 items-center justify-center rounded-full border border-neutral-200 text-neutral-300">
        <span className="h-1.5 w-1.5 rounded-full bg-current" />
      </div>
      <p className="text-sm text-neutral-600">{title}</p>
      {hint && <p className="max-w-xs text-xs text-neutral-400">{hint}</p>}
      {action && <div className="mt-1">{action}</div>}
    </div>
  );
}
