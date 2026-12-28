import { useState } from "react";
import type { InputHTMLAttributes } from "react";
import { Icon } from "../Icon";

export function SecretInput({
  id,
  label,
  value,
  onChange,
  mode = "password",
  placeholder,
  error,
  hint,
  autoFocus,
  autoComplete,
  disabled,
  size = "lg",
  inputClassName = "",
  ...rest
}: {
  id: string;
  label?: string;
  value: string;
  onChange: (value: string) => void;
  mode?: "password" | "pin" | "token";
  placeholder?: string;
  error?: string | null;
  hint?: string;
  size?: "md" | "lg";
  inputClassName?: string;
} & Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type" | "size">) {
  const [visible, setVisible] = useState(false);

  const handleChange = (raw: string) => {
    if (mode === "pin") {
      onChange(raw.replace(/\D/g, "").slice(0, 12));
    } else {
      onChange(raw);
    }
  };

  const heightCls =
    mode === "pin"
      ? "h-10 text-sm"
      : size === "lg"
        ? "h-11 text-sm"
        : "h-10 text-sm";

  return (
    <div className="w-full">
      {label && (
        <label
          htmlFor={id}
          className="mb-1.5 flex items-center justify-between text-xs font-medium text-slate-300"
        >
          <span>{label}</span>
          {hint && <span className="font-normal text-[11px] text-slate-500">{hint}</span>}
        </label>
      )}
      <div className="relative">
        <input
          {...rest}
          id={id}
          type={visible ? "text" : "password"}
          inputMode={mode === "pin" ? "numeric" : "text"}
          pattern={mode === "pin" ? "[0-9]*" : undefined}
          autoFocus={autoFocus}
          autoComplete={autoComplete}
          disabled={disabled}
          value={value}
          onChange={(e) => handleChange(e.target.value)}
          placeholder={placeholder}
          className={`${heightCls} w-full rounded-[10px] border bg-white/[0.035] pl-3.5 pr-10 text-fg backdrop-blur-md transition-all placeholder:font-sans placeholder:text-xs placeholder:tracking-normal placeholder:text-slate-600 focus:outline-none disabled:cursor-not-allowed disabled:opacity-50 ${
            error
              ? "border-danger/55 focus:border-danger focus:ring-2 focus:ring-danger/20"
              : "border-white/[0.11] hover:border-white/[0.18] focus:border-alav/60 focus:bg-white/[0.05] focus:ring-2 focus:ring-alav/20"
          } ${
            mode === "token"
              ? "font-mono text-xs"
              : mode === "pin"
                ? `font-mono tabular-nums ${visible ? "tracking-[0.2em]" : "tracking-[0.18em]"}`
                : ""
          } ${inputClassName}`}
        />
        <button
          type="button"
          onClick={() => setVisible((v) => !v)}
          aria-label={visible ? `Hide ${mode}` : `Show ${mode}`}
          title={visible ? `Hide ${mode}` : `Show ${mode}`}
          disabled={disabled}
          className="absolute right-1.5 top-1/2 flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-lg text-slate-500 transition-colors hover:bg-white/[0.06] hover:text-slate-200 disabled:opacity-40"
        >
          <Icon name={visible ? "eye-off" : "eye"} size={14} />
        </button>
      </div>
      {error && (
        <p className="mt-1.5 flex items-center gap-1.5 text-xs text-danger" role="alert">
          <Icon name="alert-triangle" size={12} className="shrink-0" />
          <span>{error}</span>
        </p>
      )}
    </div>
  );
}

