import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Icon } from "./Icon";
import type { IconName } from "./Icon";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "subtle";
type Size = "xs" | "sm" | "md";

const VARIANTS: Record<Variant, string> = {
  primary:
    "bg-alav text-ink shadow-card hover:bg-brand-200 active:bg-brand-500",
  secondary:
    "bg-raised text-slate-200 border border-line shadow-card hover:bg-hover hover:text-fg hover:border-white/20 active:bg-press",
  ghost: "text-slate-300 hover:bg-hover hover:text-fg active:bg-press",
  danger: "bg-danger text-ink hover:brightness-110 active:brightness-95",
  subtle: "bg-hover text-slate-200 hover:bg-press hover:text-fg active:bg-slate-700",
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
