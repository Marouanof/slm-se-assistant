import type { ReactNode, SelectHTMLAttributes } from "react";
import { Icon } from "./Icon";

/** A styled native select with a chevron affordance. */
export function Select({
  children,
  className = "",
  ...rest
}: SelectHTMLAttributes<HTMLSelectElement> & { children: ReactNode }) {
  return (
    <div className={`relative inline-flex items-center ${className}`}>
      <select
        {...rest}
        className="peer h-8 w-full cursor-pointer appearance-none rounded-lg border border-slate-200 bg-white pl-3 pr-8 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50 focus:border-brand-400 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800/60"
      >
        {children}
      </select>
      <Icon
        name="chevron-down"
        size={14}
        className="pointer-events-none absolute right-2.5 text-slate-400 dark:text-slate-500"
      />
    </div>
  );
}
