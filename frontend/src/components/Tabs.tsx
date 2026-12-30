import { Icon } from "./Icon";
import type { IconName } from "./Icon";

export interface TabItem {
  id: string;
  label: string;
  icon?: IconName;
}

/**
 * Segmented in-page navigation matching the app's dark surfaces. Renders
 * `role="tablist"`/`role="tab"` so keyboard + e2e role queries work, with the
 * active tab using the same `bg-alav text-ink` treatment as primary buttons.
 */
export function Tabs({
  tabs,
  value,
  onChange,
  className = "",
}: {
  tabs: TabItem[];
  value: string;
  onChange: (id: string) => void;
  className?: string;
}) {
  return (
    <div
      role="tablist"
      aria-label="Sections"
      className={`inline-flex w-fit max-w-full flex-wrap items-center gap-1 self-start rounded-[12px] border border-line bg-surface p-1 ${className}`}
    >
      {tabs.map((t) => {
        const active = t.id === value;
        return (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(t.id)}
            className={`inline-flex h-8 items-center gap-2 rounded-[9px] px-3.5 text-xs font-semibold transition-colors ${
              active ? "bg-alav text-ink shadow-card" : "text-slate-400 hover:bg-hover hover:text-fg"
            }`}
          >
            {t.icon && <Icon name={t.icon} size={14} />}
            {t.label}
          </button>
        );
      })}
    </div>
  );
}
