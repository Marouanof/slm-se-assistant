export function Toggle({
  checked,
  onChange,
  label,
  disabled = false,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  label?: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full disabled:cursor-not-allowed disabled:opacity-50 ${
        checked ? "bg-alav" : "bg-slate-700"
      }`}
    >
      <span
        className={`h-3.5 w-3.5 rounded-full transition-transform ${
          checked ? "bg-ink translate-x-[18px]" : "bg-fg translate-x-0.5"
        }`}
      />
    </button>
  );
}
