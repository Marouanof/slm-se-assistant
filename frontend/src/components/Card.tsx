import type { ReactNode } from "react";
import { Icon } from "./Icon";
import type { IconName } from "./Icon";

export function Card({
  title,
  subtitle,
  actions,
  children,
  className = "",
  bodyClassName = "",
  icon,
  padded = true,
}: {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
  className?: string;
  bodyClassName?: string;
  icon?: IconName;
  padded?: boolean;
}) {
  return (
    <section className={`rounded-[14px] border border-line bg-surface shadow-card ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 border-b border-line px-5 py-3.5">
          <div className="flex min-w-0 items-center gap-2.5">
            {icon && (
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-[9px] border border-alav/25 bg-alav/10 text-alav">
                <Icon name={icon} size={15} />
              </span>
            )}
            <div className="min-w-0">
              {title && <h2 className="truncate text-sm font-semibold tracking-[-0.014em] text-fg">{title}</h2>}
              {subtitle && <p className="mt-0.5 truncate text-xs text-slate-400">{subtitle}</p>}
            </div>
          </div>
          {actions && <div className="flex max-w-full flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={`${padded ? "p-5" : ""} ${bodyClassName}`}>{children}</div>
    </section>
  );
}
