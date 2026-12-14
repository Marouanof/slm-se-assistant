import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Icon } from "./Icon";
import type { IconName } from "./Icon";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "subtle";
type Size = "xs" | "sm" | "md";

const VARIANTS: Record<Variant, string> = {
  primary:
    "bg-slate-900 text-white hover:bg-slate-700 active:bg-slate-950 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-slate-200 dark:active:bg-white",
  secondary:
    "bg-white text-slate-700 border border-slate-200 hover:bg-slate-50 hover:text-slate-900 hover:border-slate-300 active:bg-slate-100 dark:bg-slate-900 dark:text-slate-300 dark:border-slate-800 dark:hover:bg-slate-800/60 dark:hover:text-slate-100 dark:hover:border-slate-700",
  ghost: "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-slate-100",
  danger: "bg-danger text-white hover:brightness-95 active:brightness-90",
  subtle: "bg-slate-100 text-slate-700 hover:bg-slate-200 hover:text-slate-900 active:bg-slate-300/70 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700 dark:hover:text-slate-100",
};

const SIZES: Record<Size, string> = {
  xs: "h-7 px-2.5 text-[11px] gap-1.5 rounded-[8px]",
  sm: "h-8 px-3 text-xs gap-1.5 rounded-[8px]",
  md: "h-9 px-4 text-sm gap-2 rounded-[10px]",
};

export function Button({
  variant = "secondary",
  size = "sm",
  icon,
  iconRight,
  loading = false,
  uppercase = false,
  className = "",
  children,
  disabled,
  ...rest
}: {
  variant?: Variant;
  size?: Size;
  icon?: IconName;
  iconRight?: IconName;
  loading?: boolean;
  uppercase?: boolean;
  children?: ReactNode;
} & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={`inline-flex shrink-0 items-center justify-center font-semibold whitespace-nowrap
        disabled:cursor-not-allowed disabled:opacity-50 ${SIZES[size]} ${VARIANTS[variant]}
        ${uppercase ? "uppercase tracking-[0.08em]" : ""} ${className}`}
    >
      {loading ? (
        <Icon name="loader" size={14} className="animate-spin" />
      ) : (
        icon && <Icon name={icon} size={size === "md" ? 16 : 14} />
      )}
      {children}
      {iconRight && <Icon name={iconRight} size={size === "md" ? 16 : 14} />}
    </button>
  );
}
