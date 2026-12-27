import type { ReactNode } from "react";
import { Icon } from "./Icon";
import type { IconName } from "./Icon";

/** Centered empty-state block used across screens. */
export function EmptyState({
  title,
  hint,
  action,
  icon = "sparkles",
}: {
  title: string;
  hint?: string;
  action?: ReactNode;
  icon?: IconName;
}) {
  return (
    <div className="flex flex-col items-center gap-1.5 py-10 text-center">
      <div className="flex h-11 w-11 items-center justify-center rounded-[12px] border border-line bg-raised text-slate-500">
        <Icon name={icon} size={20} />
      </div>
      <p className="mt-1.5 text-sm font-medium text-slate-300">{title}</p>
      {hint && <p className="max-w-xs text-xs leading-relaxed text-slate-500">{hint}</p>}
      {action && <div className="mt-1.5">{action}</div>}
    </div>
  );
}
