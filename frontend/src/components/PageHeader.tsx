import type { ReactNode } from "react";

/**
 * Page-level header zone (redesign).
 *
 * Gives every screen one clear "you are here / what this page does / what you
 * can do" band at the top of the content area, instead of burying actions in
 * individual card headers. Visual tokens are unchanged — this only reuses the
 * existing type scale and spacing.
 */
export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
      <div className="min-w-0">
        <h2 className="text-2xl font-bold tracking-[-0.03em] text-fg">{title}</h2>
        {description && (
          <p className="mt-1.5 max-w-[70ch] text-[13px] leading-relaxed text-slate-400">
            {description}
          </p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
