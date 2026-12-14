export function Toggle({
  checked,
  onChange,
  label,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  label?: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={() => onChange(!checked)}
      className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full ${
        checked ? "bg-slate-900 dark:bg-slate-100" : "bg-slate-300 dark:bg-slate-700"
      }`}
    >
      <span
        className={`h-3.5 w-3.5 rounded-full bg-white transition-transform dark:bg-slate-900 ${
          checked ? "translate-x-[18px]" : "translate-x-0.5"
        }`}
      />
    </button>
  );
}
