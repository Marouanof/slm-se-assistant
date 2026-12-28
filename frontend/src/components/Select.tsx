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
        className="peer h-9 w-full cursor-pointer appearance-none rounded-[10px] border border-line bg-white/[0.035] pl-3 pr-8 text-[13px] font-medium text-slate-200 shadow-card backdrop-blur-md transition-colors hover:border-white/20 hover:bg-white/[0.06] hover:text-fg focus:border-alav/60 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {children}
      </select>
      <Icon
        name="chevron-down"
        size={14}
        className="pointer-events-none absolute right-2.5 text-slate-400"
      />
    </div>
  );
}
