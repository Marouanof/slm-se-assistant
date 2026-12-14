/**
 * DevSLM logomark: a terminal prompt (`>_`) with a circuit node, set in a
 * rounded ink tile. The tile inverts in dark theme (soft-white tile, ink
 * glyph) to match the sidebar's active-item treatment.
 */
export function LogoMark({ size = 36 }: { size?: number }) {
  return (
    <span
      className="flex shrink-0 items-center justify-center rounded-[10px] bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      <svg
        width={size * 0.58}
        height={size * 0.58}
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={2.4}
        strokeLinecap="round"
        strokeLinejoin="round"
        focusable="false"
      >
        <path d="m5.5 6.5 5 5.5-5 5.5" />
        <path d="M13 17.5h5.5" />
        <circle cx="18.5" cy="6" r="1.4" fill="currentColor" stroke="none" />
      </svg>
    </span>
  );
}
